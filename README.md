# AI Web Bot

AI Web Bot is a FastAPI chat app with MongoDB accounts, invite codes, one private conversation per user, stored history and context, streamed model replies, daily message credits, and an admin usage panel. The separate public demo runs real text inference when a model is configured, without a login, file uploads, persistent history or web search. It does not put a provider key in the browser.

## Local account mode

1. Use Python 3.10+ and a running MongoDB instance. Create a virtual environment, then install `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and edit as needed. Pages and account management work without a model key; model calls return a clear unavailable message until one is configured. Use separate keys/database names for development and hosting.
3. Run `python main.py` and visit `http://127.0.0.1:8000`.
4. For a new database create the first administrator using `python -m app.create_admin YOUR_EMAIL`. The command prompts for a password without echoing it and never promotes an existing login. Then log in at `/` and use `/admin` to create an invitation.

The archive shown in the private chat is stored in MongoDB. The app's configured input/output rates are estimates, not a billing statement. Optional image analysis requires a compatible vision model; public demo deployments disable that endpoint entirely.

## Public portfolio demo

- Render's free Python web service can use `render.yaml`. Supply `MONGO_URI` and a dedicated model key in host-side secrets. Use MongoDB Atlas M0 and Groq's **Free** tier with a dedicated organization/key that has no billing method or paid fallback. The manifest requires production HTTPS cookies, a generated signing secret, and the approved `openai/gpt-oss-20b` model.
- `/demo` offers three attempts per signed browser visitor session (a 90-day cookie). Clearing cookies can give a visitor another identity, but cannot evade the independent global cap. Admins can set the cap between zero and 20 and pause or resume new admissions at `/admin/demo`. Pausing does not cancel an already admitted stream.
- MongoDB atomically reserves a daily slot before each upstream request. The gateway does not retry upstream. Requests that reached or might have reached the model still count when they fail. If the cap, database or model configuration is unavailable, the demo closes instead of opening another model path. Production hides API documentation and disables unauthenticated bootstrap and the account-mode inference endpoints.
- Guests' prompts and replies are not persisted by this app. The provider can receive each prompt and has its own data policy; there is a notice on the demo not to enter personal data. Admin telemetry stores attempt time and a coarse result, not prompt content or raw provider errors.
- Free hosts can sleep or suspend. Do not enable metered billing or use a billable key with this example. Link the portfolio only after a confirmed launch and a real model test.

## Verification

Use a disposable local MongoDB. The integration tests use a local model fixture and do not make paid requests:

```sh
pip install pytest httpx
TEST_MONGO_URI=mongodb://127.0.0.1:27017 python -m pytest -q
```
