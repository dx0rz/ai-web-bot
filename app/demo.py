"""Guest inference gateway. Never put provider credentials or provider errors in responses."""
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

HARD_CAP = 20
VISITOR_CAP = 3
VISITOR_SECONDS = 90 * 24 * 3600
COOKIE = "dx0rx_demo_visitor"
MAX_COMPLETION = 400
LOG = logging.getLogger(__name__)


def utc_now():
    return datetime.now(timezone.utc)


class DemoInput(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class DemoControl(BaseModel):
    cap: int = Field(ge=0, le=HARD_CAP)
    paused: bool


def build_demo_router(db, templates, *, enabled, secret, secure, client, model, admin_dependency):
    router = APIRouter()
    state = db.demo_state
    visitors = db.demo_visitors
    attempts = db.demo_attempts

    def init():
        state.update_one({"_id": "singleton"}, {"$setOnInsert": {"cap": HARD_CAP, "paused": False, "day": "", "count": 0}}, upsert=True)
        visitors.create_index("expires_at", expireAfterSeconds=0)
        attempts.create_index("created_at", expireAfterSeconds=7 * 24 * 3600)
        attempts.create_index([("day", 1), ("created_at", -1)])

    def visitor_id(request):
        try:
            token = jwt.decode(request.cookies.get(COOKIE, ""), secret, algorithms=["HS256"], audience="dx0rx-guest-demo")
            value = token.get("sub", "")
            return value if isinstance(value, str) and len(value) == 32 else None
        except JWTError:
            return None

    def current_count(status, day):
        return status["count"] if status["day"] == day else 0

    def reserve(guest_id):
        now = utc_now()
        day = now.date().isoformat()
        try:
            snapshot = state.find_one({"_id": "singleton"})
            if not snapshot:
                raise HTTPException(503, "The demo is temporarily unavailable.")
            if snapshot["paused"] or current_count(snapshot, day) >= min(HARD_CAP, snapshot["cap"]):
                raise HTTPException(429, "The demo is closed for now. Try again tomorrow (UTC).")
            try:
                visitors.update_one({"_id": guest_id}, {"$setOnInsert": {"count": 0, "expires_at": now + timedelta(seconds=VISITOR_SECONDS)}}, upsert=True)
            except DuplicateKeyError:
                pass
            visitor = visitors.find_one_and_update({"_id": guest_id, "count": {"$lt": VISITOR_CAP}},
                                                   {"$inc": {"count": 1}}, return_document=ReturnDocument.AFTER)
            if visitor is None:
                raise HTTPException(429, "You've used your three demo messages.")
            count_today = {"$cond": [{"$eq": ["$day", day]}, "$count", 0]}
            reserved = state.find_one_and_update(
                {"_id": "singleton", "paused": False, "day": {"$lte": day},
                 "$expr": {"$lt": [count_today, {"$min": ["$cap", HARD_CAP]}]}},
                [{"$set": {"day": day, "count": {"$add": [count_today, 1]}}}],
                return_document=ReturnDocument.AFTER,
            )
            if reserved is None:
                # No provider call was admitted. Only the visitor slot may be returned here.
                visitors.update_one({"_id": guest_id}, {"$inc": {"count": -1}})
                raise HTTPException(429, "The demo is closed for now. Try again tomorrow (UTC).")
            attempt_id = attempts.insert_one({"day": day, "created_at": now, "status": "reserved"}).inserted_id
            return visitor["count"], attempt_id
        except PyMongoError as error:
            LOG.warning("Demo admission failed: %s", type(error).__name__)
            raise HTTPException(503, "The demo is temporarily unavailable.") from None

    def finish(attempt_id, result):
        try:
            attempts.update_one({"_id": attempt_id}, {"$set": {"status": result, "finished_at": utc_now()}})
        except PyMongoError:
            LOG.warning("Could not record demo attempt status")

    def event(kind, **values):
        return f"data: {json.dumps({'type': kind, **values}, ensure_ascii=False)}\n\n"

    def generate(message, used, attempt_id):
        result = "interrupted"
        try:
            yield event("meta", used=used, limit=VISITOR_CAP)
            with client.chat.completions.create(model=model, stream=True, max_completion_tokens=MAX_COMPLETION,
                   messages=[{"role": "system", "content": "You are a short, helpful portfolio demo. Reply in the user's language."},
                             {"role": "user", "content": message}]) as stream:
                has_text = False
                for chunk in stream:
                    text = chunk.choices[0].delta.content if chunk.choices and chunk.choices[0].delta else None
                    if text:
                        has_text = True
                        yield event("token", value=text)
            result = "ok" if has_text else "empty_response"
            if not has_text:
                yield event("error", message="The model did not return an answer.")
            else:
                yield event("done")
        except Exception as error:
            result = "provider_rate_limited" if getattr(error, "status_code", 0) == 429 else "provider_unavailable"
            LOG.warning("Demo provider failed: %s", type(error).__name__)
            yield event("error", message="The model is temporarily unavailable. Try again later.")
        finally:
            finish(attempt_id, result)

    if enabled:
        @router.get("/demo", include_in_schema=False)
        def page(request: Request):
            guest_id = visitor_id(request)
            used = 0
            if guest_id:
                try:
                    row = visitors.find_one({"_id": guest_id}, {"count": 1}) or {}
                    used = row.get("count", 0)
                except PyMongoError:
                    pass
            response = templates.TemplateResponse(request=request, name="demo.html", context={"used": used, "limit": VISITOR_CAP})
            response.headers["Cache-Control"] = "no-store"
            if not guest_id:
                response.set_cookie(COOKIE, jwt.encode({"sub": secrets.token_hex(16), "aud": "dx0rx-guest-demo",
                    "exp": int(utc_now().timestamp()) + VISITOR_SECONDS}, secret, algorithm="HS256"),
                    max_age=VISITOR_SECONDS, httponly=True, secure=secure, samesite="lax", path="/demo")
            return response

        @router.post("/demo/stream", include_in_schema=False)
        async def stream(payload: DemoInput, request: Request):
            if not payload.message.strip():
                raise HTTPException(400, "Enter a message first.")
            if client is None:
                raise HTTPException(503, "The demo model is not configured.")
            guest_id = visitor_id(request)
            if not guest_id:
                raise HTTPException(403, "Open the demo page first.")
            used, attempt_id = await run_in_threadpool(reserve, guest_id)
            return StreamingResponse(generate(payload.message.strip(), used, attempt_id), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

        @router.get("/admin/demo", include_in_schema=False)
        def admin_page(request: Request, _admin=Depends(admin_dependency)):
            return templates.TemplateResponse(request=request, name="admin_demo.html", headers={"Cache-Control": "no-store"})

        @router.get("/api/admin/demo", include_in_schema=False)
        def admin_status(_admin=Depends(admin_dependency)):
            today = utc_now().date().isoformat()
            status = state.find_one({"_id": "singleton"})
            if not status:
                raise HTTPException(503, "Demo controls are unavailable.")
            recent_query = attempts.find({}, {"_id": 0, "created_at": 1, "status": 1}).sort("created_at", -1).limit(20)
            last_error = attempts.find_one({"status": {"$in": ["provider_unavailable", "provider_rate_limited", "empty_response", "interrupted"]}},
                                           {"_id": 0, "created_at": 1, "status": 1}, sort=[("created_at", -1)])
            return {"day": today, "used": current_count(status, today), "cap": status["cap"],
                    "hard_cap": HARD_CAP, "paused": status["paused"], "recent": list(recent_query),
                    "last_error": last_error}

        @router.patch("/api/admin/demo", include_in_schema=False)
        def admin_control(payload: DemoControl, admin=Depends(admin_dependency)):
            saved = state.update_one({"_id": "singleton"}, {"$set": {"cap": payload.cap, "paused": payload.paused,
                                                       "updated_at": utc_now(), "updated_by": admin["_id"]}})
            if not saved.matched_count:
                raise HTTPException(503, "Demo controls are unavailable.")
            return {"ok": True}

    return router, init
