import io
import json
import os
import secrets
import base64
import warnings
import logging
from contextlib import asynccontextmanager
import re
import bcrypt
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator, Dict, List, Optional

import pymupdf as fitz
from bson import ObjectId
from dotenv import load_dotenv
from duckduckgo_search import DDGS
from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jose import JWTError, jwt
from openai import OpenAI
from pydantic import BaseModel, EmailStr, Field
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.collection import Collection

from app.demo import build_demo_router


BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
DOTENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=DOTENV_PATH)

APP_ENV = os.getenv("APP_ENV", os.getenv("ENV", "development")).lower().strip()
IS_DEVELOPMENT = APP_ENV in {"dev", "development", "local"}


JWT_SECRET = (os.getenv("JWT_SECRET") or os.getenv("APP_SECRET") or "").strip()
if not JWT_SECRET and IS_DEVELOPMENT:
    warnings.warn("JWT_SECRET / APP_SECRET is not set. Using a temporary development secret.")
    JWT_SECRET = secrets.token_urlsafe(48)
if not JWT_SECRET:
    raise RuntimeError(
        f"Missing JWT secret. Set JWT_SECRET (preferred) or APP_SECRET in {DOTENV_PATH}."
    )

if not IS_DEVELOPMENT and (len(JWT_SECRET) < 32 or JWT_SECRET.startswith("REPLACE_")):
    raise RuntimeError("Set a random JWT_SECRET of at least 32 characters in production.")

APP_SECRET = JWT_SECRET
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("ACCESS_TOKEN_EXPIRE_HOURS", "24"))
COOKIE_SECURE = os.getenv(
    "COOKIE_SECURE",
    "false" if IS_DEVELOPMENT else "true",
).lower() == "true"

MONGO_URI = (os.getenv("MONGO_URI") or "").strip()
if not MONGO_URI and IS_DEVELOPMENT:
    warnings.warn("MONGO_URI is not set. Using local MongoDB default for development.")
    MONGO_URI = "mongodb://localhost:27017"
DATABASE_NAME = os.getenv("MONGO_DB_NAME", "ai_assistant")
OPENAI_API_KEY = (os.getenv("OPENAI_API_KEY") or "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://models.inference.ai.azure.com")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
DEFAULT_DAILY_LIMIT = int(os.getenv("DEFAULT_DAILY_LIMIT", "200"))
MAX_CONTEXT_CHARS = int(os.getenv("MAX_CONTEXT_CHARS", "14000"))
ALLOW_SELF_INVITE_CREATE = IS_DEVELOPMENT and os.getenv("ALLOW_SELF_INVITE_CREATE", "false").lower() == "true"
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

COST_INPUT_PER_1K = float(os.getenv("COST_INPUT_PER_1K", "0.005"))
COST_OUTPUT_PER_1K = float(os.getenv("COST_OUTPUT_PER_1K", "0.015"))

if not MONGO_URI:
    raise RuntimeError(
        f"MONGO_URI is required. Set it in {DOTENV_PATH} or export it before running the app."
    )
if DEMO_MODE and not IS_DEVELOPMENT and (OPENAI_BASE_URL.rstrip("/") != "https://api.groq.com/openai/v1" or OPENAI_MODEL != "openai/gpt-oss-20b"):
    raise RuntimeError("Deploy the public demo only with the configured Groq model.")
if not IS_DEVELOPMENT and not COOKIE_SECURE:
    raise RuntimeError("Production authentication requires HTTPS cookies.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_indexes()
    if DEMO_MODE:
        init_demo()
    yield


app = FastAPI(title="dx0rx", version="1.1.0", lifespan=lifespan,
              docs_url="/docs" if IS_DEVELOPMENT else None,
              redoc_url="/redoc" if IS_DEVELOPMENT else None,
              openapi_url="/openapi.json" if IS_DEVELOPMENT else None)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _error: RequestValidationError):
    # Do not reflect submitted passwords, prompts or other body content.
    return JSONResponse({"detail": "Check the input and try again."}, status_code=422)


@app.middleware("http")
async def response_security(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response

mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=4000, timeoutMS=6000)
db = mongo_client[DATABASE_NAME]

users_col: Collection = db.users
invites_col: Collection = db.invitation_codes
sessions_col: Collection = db.chat_sessions
messages_col: Collection = db.chat_messages
memory_col: Collection = db.user_memory
usage_col: Collection = db.usage_daily
cost_col: Collection = db.api_costs
uploaded_docs_col: Collection = db.session_documents

bearer_security = HTTPBearer(auto_error=False)

openai_client = OpenAI(base_url=OPENAI_BASE_URL, api_key=OPENAI_API_KEY, max_retries=0, timeout=20) if OPENAI_API_KEY and not OPENAI_API_KEY.startswith("REPLACE_") else None


class RegisterPayload(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    invitation_code: str = Field(min_length=1, max_length=100)


class LoginPayload(BaseModel):
    email: EmailStr
    password: str


class ChatPayload(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: Optional[str] = None
    use_web_search: bool = False


class NewInvitePayload(BaseModel):
    max_uses: int = 1
    expires_in_days: int = 30
    code: Optional[str] = None


class UserUpdatePayload(BaseModel):
    is_blocked: Optional[bool] = None
    daily_limit: Optional[int] = None
    role: Optional[str] = None


class AdminPasswordUpdatePayload(BaseModel):
    new_password: str


class UserOut(BaseModel):
    id: str
    username: str
    role: str
    email: Optional[EmailStr] = None


class AuthResponse(BaseModel):
    ok: bool
    user: UserOut


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_expired_datetime(value: Any) -> bool:
    if not value or not isinstance(value, datetime):
        return False
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return datetime.utcnow() > value
    return utc_now() > value.astimezone(timezone.utc)


def mongo_to_json_compatible(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {key: mongo_to_json_compatible(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mongo_to_json_compatible(item) for item in value]
    if isinstance(value, tuple):
        return [mongo_to_json_compatible(item) for item in value]
    return value


def object_id_to_str(document: Dict[str, Any]) -> Dict[str, Any]:
    mapped = mongo_to_json_compatible(dict(document))
    if "_id" in mapped:
        mapped["id"] = mapped["_id"]
    return mapped


def serialize_user_out(user_document: Dict[str, Any]) -> Dict[str, Any]:
    user = object_id_to_str(user_document)
    raw_email = user.get("email")
    email_value: Optional[str] = None
    if isinstance(raw_email, str):
        normalized = raw_email.strip().lower()
        if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", normalized):
            email_value = normalized
    return {
        "id": str(user.get("id") or user.get("_id") or ""),
        "username": str(user.get("username") or ""),
        "role": str(user.get("role") or "user"),
        "email": email_value,
    }


def create_access_token(user_id: str, role: str) -> str:
    expire_at = utc_now() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": user_id,
        "role": role,
        "exp": int(expire_at.timestamp()),
        "iat": int(utc_now().timestamp()),
    }
    return jwt.encode(payload, APP_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(token, APP_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from error


def hash_password(password: str) -> str:
    value = password.encode("utf-8")
    if not 8 <= len(value) <= 72:
        raise HTTPException(status_code=400, detail="Password must be 8 to 72 bytes.")
    return bcrypt.hashpw(value, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, AttributeError):
        return False


def get_token_from_request(
    access_token: Optional[str] = Cookie(default=None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_security),
) -> Optional[str]:
    if access_token:
        return access_token
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    return None


def get_current_user(token: Optional[str] = Depends(get_token_from_request)) -> Dict[str, Any]:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_access_token(token)
    if not ObjectId.is_valid(payload.get("sub", "")):
        raise HTTPException(status_code=401, detail="Invalid account token")
    user = users_col.find_one({"_id": ObjectId(payload["sub"])})
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.get("is_blocked"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is blocked")
    return user


def get_admin_user(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access only")
    return current_user


def ensure_indexes() -> None:
    users_col.create_index("email", unique=True)
    users_col.create_index("username", unique=True)
    invites_col.create_index("code", unique=True)
    sessions_col.create_index([("user_id", 1), ("updated_at", -1)])
    messages_col.create_index([("session_id", 1), ("created_at", 1)])
    memory_col.create_index("user_id", unique=True)
    usage_col.create_index([("user_id", 1), ("date", 1)], unique=True)
    cost_col.create_index([("user_id", 1), ("date", 1)], unique=True)
    uploaded_docs_col.create_index([("session_id", 1), ("user_id", 1)])



def reserve_invitation(code: str) -> Dict[str, Any]:
    invitation = invites_col.find_one_and_update(
        {"code": code, "is_active": True,
         "$or": [{"expires_at": None}, {"expires_at": {"$gt": utc_now()}}],
         "$expr": {"$lt": ["$uses", "$max_uses"]}},
        {"$inc": {"uses": 1}, "$set": {"updated_at": utc_now()}},
    )
    if not invitation:
        raise HTTPException(400, "Invitation is invalid, expired or already used.")
    return invitation


def get_or_create_session(user_id: ObjectId, session_id: Optional[str], seed_text: str) -> Dict[str, Any]:
    if session_id:
        try:
            existing = sessions_col.find_one({"_id": ObjectId(session_id), "user_id": user_id})
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid session id")
        if not existing:
            raise HTTPException(status_code=404, detail="Session not found")
        return existing

    title = seed_text.strip()[:60] or "New Chat"
    now = utc_now()
    created = {
        "user_id": user_id,
        "title": title,
        "created_at": now,
        "updated_at": now,
        "last_message_preview": "",
    }
    result = sessions_col.insert_one(created)
    created["_id"] = result.inserted_id
    return created


def get_or_create_single_session(user_id: ObjectId, seed_text: str = "الدردشة الرئيسية") -> Dict[str, Any]:
    existing = sessions_col.find_one({"user_id": user_id})
    if existing:
        return existing
    now = utc_now()
    created = {
        "user_id": user_id,
        "title": (seed_text or "الدردشة الرئيسية")[:60],
        "created_at": now,
        "updated_at": now,
        "last_message_preview": "",
    }
    result = sessions_col.insert_one(created)
    created["_id"] = result.inserted_id
    return created


def save_message(user_id: ObjectId, session_id: ObjectId, role: str, content: str, message_type: str = "text") -> None:
    messages_col.insert_one(
        {
            "user_id": user_id,
            "session_id": session_id,
            "role": role,
            "type": message_type,
            "content": content,
            "created_at": utc_now(),
        }
    )


def get_user_memory(user_id: ObjectId) -> str:
    record = memory_col.find_one({"user_id": user_id})
    return record.get("memory", "") if record else ""


def update_user_memory(user_id: ObjectId, user_input: str) -> None:
    existing = get_user_memory(user_id)
    updated_memory = (existing + " | " + user_input)[-2500:]
    memory_col.update_one(
        {"user_id": user_id},
        {"$set": {"memory": updated_memory, "updated_at": utc_now()}},
        upsert=True,
    )


def web_search(query: str) -> str:
    try:
        snippets: List[str] = []
        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=3):
                snippets.append(f"- {item.get('title', '')}: {item.get('body', '')}")
        return "\n".join(snippets)[:3000]
    except Exception:
        return ""


def read_uploaded_file_content(file_bytes: bytes, file_name: str) -> str:
    lowered = file_name.lower()
    if lowered.endswith(".pdf"):
        with fitz.open(stream=io.BytesIO(file_bytes), filetype="pdf") as pdf_document:
            return "\n".join(page.get_text() for page in pdf_document)
    try:
        return file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return file_bytes.decode("latin-1", errors="ignore")


def get_session_documents_context(user_id: ObjectId, session_id: ObjectId) -> str:
    documents = list(uploaded_docs_col.find({"user_id": user_id, "session_id": session_id}).sort("created_at", -1).limit(8))
    if not documents:
        return ""

    merged_parts: List[str] = []
    current_chars = 0
    for document in documents:
        section = f"\n[File: {document['file_name']}]\n{document['content']}\n"
        if current_chars + len(section) > MAX_CONTEXT_CHARS:
            break
        merged_parts.append(section)
        current_chars += len(section)
    return "\n".join(merged_parts)


def get_recent_chat_context(user_id: ObjectId, session_id: ObjectId, limit: int = 10) -> List[Dict[str, str]]:
    recent_messages = list(
        messages_col.find(
            {"user_id": user_id, "session_id": session_id, "role": {"$in": ["user", "assistant"]}}
        )
        .sort("created_at", -1)
        .limit(max(1, limit))
    )
    recent_messages.reverse()

    context_messages: List[Dict[str, str]] = []
    for item in recent_messages:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            context_messages.append({"role": role, "content": content})
    return context_messages


def is_image_upload(upload_file: UploadFile) -> bool:
    content_type = (upload_file.content_type or "").lower()
    file_name = (upload_file.filename or "").lower()
    if content_type.startswith("image/"):
        return True
    return file_name.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"))


def analyze_image_with_vision(file_bytes: bytes, file_name: str, content_type: Optional[str]) -> Dict[str, Any]:
    mime_type = (content_type or "").lower().strip()
    if not mime_type.startswith("image/"):
        mime_type = "image/jpeg"

    encoded_image = base64.b64encode(file_bytes).decode("utf-8")
    image_data_url = f"data:{mime_type};base64,{encoded_image}"

    response = openai_client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"حلّل الصورة المرفوعة ({file_name}) بدقة، واستخرج النصوص والعناصر المهمة، ثم قدم ملخصًا عمليًا وواضحًا.",
                    },
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }
        ],
    )

    analysis_text = (response.choices[0].message.content or "").strip() or "تعذر تحليل الصورة حالياً."
    prompt_tokens = int(getattr(response.usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(response.usage, "completion_tokens", 0) or 0)
    return {
        "analysis": analysis_text,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }


def consume_daily_credit(user: Dict[str, Any]) -> Dict[str, int]:
    date_key = utc_now().strftime("%Y-%m-%d")
    user_id = user["_id"]
    limit = int(user.get("daily_limit", DEFAULT_DAILY_LIMIT))
    identity = {"user_id": user_id, "date": date_key}
    try:
        usage_col.update_one(identity, {"$setOnInsert": {"count": 0, "created_at": utc_now()}}, upsert=True)
    except DuplicateKeyError:
        pass
    usage = usage_col.find_one_and_update(
        {**identity, "count": {"$lt": limit}}, {"$inc": {"count": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if usage is None:
        raise HTTPException(status_code=429, detail=f"Daily credit limit reached ({limit}/day)")
    return {"used": int(usage["count"]), "limit": limit}


def add_cost_usage(user_id: ObjectId, prompt_tokens: int, completion_tokens: int) -> None:
    date_key = utc_now().strftime("%Y-%m-%d")
    input_cost = (prompt_tokens / 1000.0) * COST_INPUT_PER_1K
    output_cost = (completion_tokens / 1000.0) * COST_OUTPUT_PER_1K
    total_cost = input_cost + output_cost
    cost_col.update_one(
        {"user_id": user_id, "date": date_key},
        {
            "$inc": {
                "prompt_tokens": int(prompt_tokens),
                "completion_tokens": int(completion_tokens),
                "total_cost": float(total_cost),
            },
            "$setOnInsert": {"created_at": utc_now()},
        },
        upsert=True,
    )


@app.get("/", response_class=HTMLResponse)
def root_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="login.html", context={"demo_enabled": DEMO_MODE})


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="register.html", context={"demo_enabled": DEMO_MODE})


@app.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request, _user: Dict[str, Any] = Depends(get_current_user)) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="chat.html", context={"demo_enabled": DEMO_MODE})


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, _admin: Dict[str, Any] = Depends(get_admin_user)) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="admin.html", context={"demo_enabled": DEMO_MODE})


@app.post("/api/auth/register", response_model=AuthResponse)
def register_user(payload: RegisterPayload, response: Response) -> Dict[str, Any]:
    existing_email = users_col.find_one({"email": payload.email.lower().strip()})
    if existing_email:
        raise HTTPException(status_code=409, detail="Email already exists")
    username = payload.username.strip()
    if len(username) < 2:
        raise HTTPException(400, "Username must be at least two characters.")
    existing_username = users_col.find_one({"username": username})
    if existing_username:
        raise HTTPException(status_code=409, detail="Username already exists")

    user_document = {
        "username": payload.username.strip(),
        "email": payload.email.lower().strip(),
        "password_hash": hash_password(payload.password),
        "role": "user",
        "is_blocked": False,
        "daily_limit": DEFAULT_DAILY_LIMIT,
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }
    invitation = reserve_invitation(payload.invitation_code.strip())
    try:
        inserted = users_col.insert_one(user_document)
    except DuplicateKeyError:
        invites_col.update_one({"_id": invitation["_id"]}, {"$inc": {"uses": -1}})
        raise HTTPException(409, "Email or username already exists.") from None

    user_document["_id"] = inserted.inserted_id
    token = create_access_token(str(inserted.inserted_id), user_document["role"])

    response.set_cookie("access_token", token, httponly=True, secure=COOKIE_SECURE, samesite="lax", max_age=ACCESS_TOKEN_EXPIRE_HOURS * 3600)
    return {"ok": True, "user": serialize_user_out(user_document)}


@app.post("/api/auth/login", response_model=AuthResponse)
def login_user(payload: LoginPayload, response: Response) -> Dict[str, Any]:
    user = users_col.find_one({"email": payload.email.lower().strip()})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if user.get("is_blocked"):
        raise HTTPException(status_code=403, detail="Account is blocked")

    token = create_access_token(str(user["_id"]), user.get("role", "user"))
    users_col.update_one({"_id": user["_id"]}, {"$set": {"last_login": utc_now()}})
    response.set_cookie("access_token", token, httponly=True, secure=COOKIE_SECURE, samesite="lax", max_age=ACCESS_TOKEN_EXPIRE_HOURS * 3600)
    return {"ok": True, "user": serialize_user_out(user)}


@app.post("/api/auth/logout")
def logout_user() -> JSONResponse:
    response = JSONResponse({"ok": True})
    response.delete_cookie("access_token")
    return response


@app.get("/api/auth/me")
def auth_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    date_key = utc_now().strftime("%Y-%m-%d")
    usage = usage_col.find_one({"user_id": current_user["_id"], "date": date_key}) or {"count": 0}
    return {
        "id": str(current_user["_id"]),
        "username": current_user["username"],
        "email": current_user["email"],
        "role": current_user.get("role", "user"),
        "daily_limit": current_user.get("daily_limit", DEFAULT_DAILY_LIMIT),
        "used_today": int(usage.get("count", 0)),
    }


@app.get("/api/chat/sessions")
def list_sessions(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    main_session = get_or_create_single_session(current_user["_id"], "الدردشة الرئيسية")
    return {"items": [object_id_to_str(main_session)]}


@app.get("/api/chat/sessions/{session_id}/messages")
def list_messages(session_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    try:
        target_session_id = ObjectId(session_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid session id")

    session = sessions_col.find_one({"_id": target_session_id, "user_id": current_user["_id"]})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = list(messages_col.find({"session_id": target_session_id, "user_id": current_user["_id"]}).sort("created_at", 1))
    return {"items": [object_id_to_str(item) for item in messages]}


@app.post("/api/chat/sessions/new")
def create_session(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    main_session = get_or_create_single_session(current_user["_id"], "الدردشة الرئيسية")
    return {"session": object_id_to_str(main_session)}


@app.post("/api/chat/upload")
async def upload_session_files(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if DEMO_MODE:
        raise HTTPException(403, "File uploads are disabled on this demo deployment.")
    if len(files) > 5:
        raise HTTPException(413, "Upload up to five files at a time.")
    del session_id
    session = get_or_create_single_session(current_user["_id"], "الدردشة الرئيسية")
    target_session_id = session["_id"]

    uploaded: List[Dict[str, Any]] = []
    analyses: List[Dict[str, Any]] = []
    latest_credits: Optional[Dict[str, int]] = None

    for file in files:
        file_bytes = await file.read(10 * 1024 * 1024 + 1)
        if len(file_bytes) > 10 * 1024 * 1024:
            raise HTTPException(413, "Each file must be 10 MB or less.")
        file_name = file.filename or "untitled"

        if is_image_upload(file):
            if openai_client is None:
                raise HTTPException(503, "No model is configured for image analysis.")
            latest_credits = consume_daily_credit(current_user)
            try:
                vision_result = analyze_image_with_vision(file_bytes, file_name, file.content_type)
            except Exception as error:
                logging.getLogger(__name__).warning("Image analysis failed: %s", type(error).__name__)
                raise HTTPException(502, "Image analysis is temporarily unavailable.") from None
            add_cost_usage(current_user["_id"], vision_result["prompt_tokens"], vision_result["completion_tokens"])

            user_notice = f"[تم رفع صورة: {file_name}]"
            save_message(current_user["_id"], target_session_id, "user", user_notice, message_type="image")
            save_message(current_user["_id"], target_session_id, "assistant", vision_result["analysis"], message_type="vision")

            uploaded_docs_col.insert_one(
                {
                    "user_id": current_user["_id"],
                    "session_id": target_session_id,
                    "file_name": file_name,
                    "content": vision_result["analysis"][:12000],
                    "size_bytes": len(file_bytes),
                    "created_at": utc_now(),
                }
            )

            sessions_col.update_one(
                {"_id": target_session_id, "user_id": current_user["_id"]},
                {
                    "$set": {
                        "updated_at": utc_now(),
                        "last_message_preview": vision_result["analysis"][:120],
                    }
                },
            )

            uploaded.append({"file_name": file_name, "type": "image", "chars": len(vision_result["analysis"])})
            analyses.append({"file_name": file_name, "analysis": vision_result["analysis"]})
            continue

        try:
            extracted = read_uploaded_file_content(file_bytes, file_name)
        except (ValueError, RuntimeError):
            raise HTTPException(400, "Could not read the uploaded file.") from None
        normalized = extracted.strip()
        if not normalized:
            continue

        stored_content = normalized[:12000]
        uploaded_docs_col.insert_one(
            {
                "user_id": current_user["_id"],
                "session_id": target_session_id,
                "file_name": file_name,
                "content": stored_content,
                "size_bytes": len(file_bytes),
                "created_at": utc_now(),
            }
        )
        uploaded.append({"file_name": file_name, "type": "document", "chars": len(stored_content)})

    if not uploaded and not analyses:
        raise HTTPException(status_code=400, detail="No readable content extracted from files")

    return {
        "ok": True,
        "uploaded": uploaded,
        "analyses": analyses,
        "credits": latest_credits,
    }


@app.post("/api/chat/stream")
def stream_chat(payload: ChatPayload, current_user: Dict[str, Any] = Depends(get_current_user)) -> StreamingResponse:
    if DEMO_MODE:
        raise HTTPException(403, "Use the public demo to chat on this deployment.")
    if openai_client is None:
        raise HTTPException(503, "No model is configured. Set OPENAI_API_KEY on the server.")
    if not payload.message.strip():
        raise HTTPException(400, "Enter a message first.")
    credits = consume_daily_credit(current_user)
    session = get_or_create_single_session(current_user["_id"], payload.message)
    session_id = session["_id"]

    memory_text = get_user_memory(current_user["_id"]) or "لا توجد ذكريات سابقة."
    web_context = web_search(payload.message) if payload.use_web_search else ""
    files_context = get_session_documents_context(current_user["_id"], session_id)
    recent_chat_messages = get_recent_chat_context(current_user["_id"], session_id, limit=10)

    context_blocks: List[str] = []
    if files_context:
        context_blocks.append(f"[سياق الملفات المرفوعة]\n{files_context}")
    if web_context:
        context_blocks.append(f"[معلومات حية من الإنترنت]\n{web_context}")
    extra_context = "\n\n".join(context_blocks)

    messages = [{"role": "system", "content": f"أنت مساعد ذكي احترافي. ذاكرة المستخدم الشخصية: {memory_text}"}]
    messages.extend(recent_chat_messages)
    messages.append({"role": "user", "content": f"{payload.message}\n\n{extra_context}".strip()})

    save_message(current_user["_id"], session_id, "user", payload.message)

    def event_generator() -> Iterator[str]:
        assistant_reply_fragments: List[str] = []
        prompt_tokens = 0
        completion_tokens = 0
        try:
            stream = openai_client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=messages,
                stream=True,
                stream_options={"include_usage": True},
            )
            with stream:
                for chunk in stream:
                    delta = chunk.choices[0].delta.content if chunk.choices and chunk.choices[0].delta else None
                    if delta:
                        assistant_reply_fragments.append(delta)
                        yield f"data: {json.dumps({'type': 'token', 'value': delta}, ensure_ascii=False)}\n\n"
                    if getattr(chunk, "usage", None):
                        prompt_tokens = int(getattr(chunk.usage, "prompt_tokens", 0) or 0)
                        completion_tokens = int(getattr(chunk.usage, "completion_tokens", 0) or 0)

            final_text = "".join(assistant_reply_fragments).strip()
            if not final_text:
                final_text = "تعذر إنشاء رد حالياً."

            save_message(current_user["_id"], session_id, "assistant", final_text)
            update_user_memory(current_user["_id"], payload.message)
            sessions_col.update_one(
                {"_id": session_id},
                {
                    "$set": {
                        "updated_at": utc_now(),
                        "last_message_preview": final_text[:120],
                    }
                },
            )

            if prompt_tokens == 0 and completion_tokens == 0:
                prompt_tokens = max(1, len(payload.message) // 4)
                completion_tokens = max(1, len(final_text) // 4)
            add_cost_usage(current_user["_id"], prompt_tokens, completion_tokens)

            yield f"data: {json.dumps({'type': 'meta', 'used': credits['used'], 'limit': credits['limit'], 'session_id': str(session_id)}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
        except Exception as error:
            logging.getLogger(__name__).warning("Model stream failed: %s", type(error).__name__)
            yield 'data: {"type":"error","message":"The model is temporarily unavailable."}\n\n'

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/api/admin/users")
def admin_list_users(admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    users = list(users_col.find({}).sort("created_at", -1).limit(500))
    items = []
    for user in users:
        date_key = utc_now().strftime("%Y-%m-%d")
        usage = usage_col.find_one({"user_id": user["_id"], "date": date_key}) or {"count": 0}
        items.append(
            {
                "id": str(user["_id"]),
                "username": user.get("username"),
                "email": user.get("email"),
                "role": user.get("role", "user"),
                "is_blocked": bool(user.get("is_blocked", False)),
                "daily_limit": int(user.get("daily_limit", DEFAULT_DAILY_LIMIT)),
                "used_today": int(usage.get("count", 0)),
                "created_at": user.get("created_at"),
            }
        )
    return {"items": items}


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(user_id: str, payload: UserUpdatePayload, admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    try:
        target_id = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user id")

    updates: Dict[str, Any] = {"updated_at": utc_now()}
    if payload.is_blocked is not None:
        updates["is_blocked"] = payload.is_blocked
    if payload.daily_limit is not None:
        updates["daily_limit"] = max(1, payload.daily_limit)
    if payload.role is not None:
        if payload.role not in {"user", "admin"}:
            raise HTTPException(status_code=400, detail="Invalid role")
        updates["role"] = payload.role

    users_col.update_one({"_id": target_id}, {"$set": updates})
    return {"ok": True}


@app.post("/api/admin/users/{user_id}/password")
def admin_change_user_password(
    user_id: str,
    payload: AdminPasswordUpdatePayload,
    admin_user: Dict[str, Any] = Depends(get_admin_user),
) -> Dict[str, Any]:
    del admin_user
    try:
        target_id = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user id")

    target_user = users_col.find_one({"_id": target_id})
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    password = (payload.new_password or "").strip()
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if len(password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password is too long (max 72 bytes)")

    users_col.update_one(
        {"_id": target_id},
        {
            "$set": {
                "password_hash": hash_password(password),
                "updated_at": utc_now(),
                "is_blocked": False,
            }
        },
    )
    return {"ok": True}


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: str, admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    try:
        target_id = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user id")

    if target_id == admin_user["_id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own admin account")

    target_user = users_col.find_one({"_id": target_id})
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    session_ids = [item["_id"] for item in sessions_col.find({"user_id": target_id}, {"_id": 1})]

    users_col.delete_one({"_id": target_id})
    memory_col.delete_one({"user_id": target_id})
    usage_col.delete_many({"user_id": target_id})
    cost_col.delete_many({"user_id": target_id})
    sessions_col.delete_many({"user_id": target_id})
    messages_col.delete_many({"user_id": target_id})
    uploaded_docs_col.delete_many({"user_id": target_id})

    if session_ids:
        messages_col.delete_many({"session_id": {"$in": session_ids}})
        uploaded_docs_col.delete_many({"session_id": {"$in": session_ids}})

    return {"ok": True}


@app.post("/api/admin/invites")
def admin_create_invite(payload: NewInvitePayload, admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    requested_code = (payload.code or "").strip()
    if requested_code:
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,40}", requested_code):
            raise HTTPException(
                status_code=400,
                detail="Invalid code format. Use 4-40 chars: letters, numbers, _ or -",
            )
        existing = invites_col.find_one({"code": requested_code})
        if existing:
            raise HTTPException(status_code=409, detail="Invitation code already exists")
        code = requested_code
    else:
        code = secrets.token_urlsafe(12)

    invite = {
        "code": code,
        "is_active": True,
        "uses": 0,
        "max_uses": max(1, payload.max_uses),
        "created_by": admin_user["_id"],
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "expires_at": utc_now() + timedelta(days=max(1, payload.expires_in_days)),
    }
    invites_col.insert_one(invite)
    return {"ok": True, "invite": object_id_to_str(invite)}


@app.get("/api/admin/invites")
def admin_list_invites(admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    invites = list(invites_col.find({}).sort("created_at", -1).limit(200))
    return {"items": [object_id_to_str(item) for item in invites]}


@app.patch("/api/admin/invites/{invite_id}/toggle")
def admin_toggle_invite(invite_id: str, admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    try:
        target_id = ObjectId(invite_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid invitation id")

    invitation = invites_col.find_one({"_id": target_id})
    if not invitation:
        raise HTTPException(status_code=404, detail="Invitation not found")
    invites_col.update_one(
        {"_id": target_id},
        {"$set": {"is_active": not invitation.get("is_active", True), "updated_at": utc_now()}},
    )
    return {"ok": True}


@app.delete("/api/admin/invites/{invite_id}")
def admin_delete_invite(invite_id: str, admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    try:
        target_id = ObjectId(invite_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid invitation id")

    deleted = invites_col.delete_one({"_id": target_id})
    if deleted.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Invitation not found")
    return {"ok": True}


@app.get("/api/admin/stats")
def admin_stats(admin_user: Dict[str, Any] = Depends(get_admin_user)) -> Dict[str, Any]:
    del admin_user
    total_users = users_col.count_documents({})
    blocked_users = users_col.count_documents({"is_blocked": True})
    active_invites = invites_col.count_documents({"is_active": True})

    date_key = utc_now().strftime("%Y-%m-%d")
    usage_today = list(usage_col.find({"date": date_key}))
    messages_today = sum(int(item.get("count", 0)) for item in usage_today)

    cost_today_cursor = list(cost_col.find({"date": date_key}))
    total_cost_today = sum(float(item.get("total_cost", 0.0)) for item in cost_today_cursor)
    total_prompt_tokens = sum(int(item.get("prompt_tokens", 0)) for item in cost_today_cursor)
    total_completion_tokens = sum(int(item.get("completion_tokens", 0)) for item in cost_today_cursor)

    return {
        "total_users": total_users,
        "blocked_users": blocked_users,
        "active_invites": active_invites,
        "messages_today": messages_today,
        "total_cost_today": round(total_cost_today, 6),
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
    }


@app.post("/api/admin/bootstrap-invite")
def bootstrap_invite() -> Dict[str, Any]:
    if not ALLOW_SELF_INVITE_CREATE:
        raise HTTPException(status_code=403, detail="Bootstrap invite creation is disabled")
    if users_col.count_documents({}) > 0:
        raise HTTPException(status_code=403, detail="Bootstrap invite is available only before first user")
    code = secrets.token_urlsafe(12)
    invite = {
        "code": code,
        "is_active": True,
        "uses": 0,
        "max_uses": 1,
        "created_by": "system",
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "expires_at": utc_now() + timedelta(days=3),
    }
    invites_col.insert_one(invite)
    return {"ok": True, "invite_code": code}

demo_router, init_demo = build_demo_router(
    db, templates, enabled=DEMO_MODE, secret=JWT_SECRET, secure=COOKIE_SECURE,
    client=openai_client, model=OPENAI_MODEL, admin_dependency=get_admin_user,
)
app.include_router(demo_router)
