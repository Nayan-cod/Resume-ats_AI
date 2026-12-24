"""
ResumeAI ATS — FastAPI application entry point.

Responsibilities:
  - App / middleware / static-files setup.
  - WebSocket connection manager.
  - Register all routers.
  - Chatbot KB initialisation (background thread).
  - Legacy single-resume analysis endpoint (landing-page demo).
  - Chat endpoint.
  - Global error handlers for consistent error response shapes.
"""
import os
import re
import shutil
import threading
import uuid
from dataclasses import dataclass
from typing import Iterable, List, Literal

from fastapi import FastAPI, UploadFile, File, Form, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from starlette.middleware.base import BaseHTTPMiddleware

load_dotenv()

from services import auth, parser, privacy, matcher, database, chatbot, security
from routers import auth as auth_router
from routers import jobs as jobs_router
from routers import applications as applications_router
from routers import settings as settings_router

# ── App Setup ──────────────────────────────────────────────────────────────────

app = FastAPI(
    title="ResumeAI ATS API",
    version="1.0.0",
    description="AI-powered Applicant Tracking System backend.",
)

# Explicit deny-by-default public route allowlist.
# Every HTTP request not matching an entry below requires a valid Bearer JWT.
_PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/"),
    ("GET", "/api/public-stats"),
    ("POST", "/api/register"),
    ("POST", "/api/login"),
    ("POST", "/api/forgot-password"),
    ("POST", "/api/reset-password"),
    ("POST", "/analyze"),
    ("POST", "/api/chat"),
})

# Path prefixes and exact endpoints restricted to HR role (defense-in-depth).
_HR_ONLY_EXACT_PATHS: frozenset[str] = frozenset({
    "/api/candidates",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
    "/openapi.json",
})


_IS_PRODUCTION = os.getenv("RENDER") == "true" or os.getenv("ENV") == "production"


def _add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if _IS_PRODUCTION:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


class AccessControlMiddleware(BaseHTTPMiddleware):
    """
    Deny-by-default access control middleware.
    Rejects unauthenticated requests to any endpoint outside `_PUBLIC_ROUTES`,
    enforces role boundaries on HR and candidate route namespaces,
    and attaches baseline HTTP security headers.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            return _add_security_headers(await call_next(request))

        path = request.url.path.rstrip("/") or "/"
        if (request.method, path) in _PUBLIC_ROUTES:
            return _add_security_headers(await call_next(request))

        try:
            user = auth.authenticate_request(request)
        except HTTPException as exc:
            return _add_security_headers(
                JSONResponse(
                    status_code=exc.status_code,
                    content={"success": False, "error": {"code": exc.status_code, "message": exc.detail}},
                )
            )

        role = user.get("role")
        if (path.startswith("/api/hr/") or path == "/api/hr" or path in _HR_ONLY_EXACT_PATHS) and role != "hr":
            return _add_security_headers(
                JSONResponse(
                    status_code=403,
                    content={"success": False, "error": {"code": 403, "message": "Access denied. Requires 'hr' role."}},
                )
            )

        if path == "/api/my-applications" and role != "candidate":
            return _add_security_headers(
                JSONResponse(
                    status_code=403,
                    content={"success": False, "error": {"code": 403, "message": "Access denied. Requires 'candidate' role."}},
                )
            )

        return _add_security_headers(await call_next(request))


origins = [o.strip().rstrip('/') for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
default_origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "https://resume-ats-ai-theta.vercel.app"
]
for default in default_origins:
    if default not in origins:
        origins.append(default)

_cors_origin_regex = os.getenv("CORS_ORIGIN_REGEX", "").strip() or None
_compiled_origin_regex = re.compile(_cors_origin_regex) if _cors_origin_regex else None

# Register AccessControlMiddleware first so CORSMiddleware wraps it as outermost layer
# and attaches CORS headers even on 401/403 responses.
app.add_middleware(AccessControlMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=_cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TEMP_DIR = os.getenv("TEMP_DIR", "temp")

# ── Global Error Handlers ──────────────────────────────────────────────────────

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """
    Return a consistent error shape for all HTTPExceptions:
    { success: false, error: { code, message } }
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.status_code,
                "message": exc.detail,
            },
        },
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """
    Catch-all for unhandled exceptions. Returns a safe generic message
    so internal details (stack traces, DB errors) are never exposed to clients.
    """
    print(f"[UNHANDLED ERROR] {request.method} {request.url}: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {
                "code": 500,
                # [ACTION NEEDED]: In production, never expose raw exc details.
                # Switch to a generic message once debugging is complete.
                "message": "An unexpected server error occurred. Please try again later.",
            },
        },
    )

# ── WebSocket Manager ──────────────────────────────────────────────────────────

@dataclass
class _WSClient:
    websocket: WebSocket
    user_id: int | None
    role: str  # 'hr', 'candidate', or 'public'


class ConnectionManager:
    """Manages WebSocket connections with per-user targeting and public-stats isolation."""

    def __init__(self):
        self.active_connections: List[_WSClient] = []

    async def connect(self, websocket: WebSocket, user_id: int | None = None, role: str = "public"):
        """Accept a WebSocket connection and record its authenticated identity (or 'public')."""
        await websocket.accept()
        self.active_connections.append(_WSClient(websocket=websocket, user_id=user_id, role=role))
        print(f"[WS] Client connected (role={role}). Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket from the active pool on disconnect."""
        self.active_connections = [c for c in self.active_connections if c.websocket is not websocket]
        print(f"[WS] Client disconnected. Total: {len(self.active_connections)}")

    async def _send_filtered(self, message: dict, predicate):
        dead: list[WebSocket] = []
        for client in list(self.active_connections):
            if not predicate(client):
                continue
            try:
                await client.websocket.send_json(message)
            except Exception:
                dead.append(client.websocket)
        for ws in dead:
            self.disconnect(ws)

    async def broadcast_public(self, message: dict):
        """Broadcast aggregate non-PII messages (e.g., stats_update) to all clients."""
        await self._send_filtered(message, lambda _client: True)

    async def send_to_user(self, user_id: int, message: dict):
        """Deliver a private event exclusively to sockets authenticated as `user_id`."""
        await self._send_filtered(message, lambda client: client.user_id == user_id)

    async def send_to_users(self, user_ids: Iterable[int], message: dict):
        """Deliver a private event exclusively to sockets in `user_ids`."""
        allowed = set(user_ids)
        await self._send_filtered(message, lambda client: client.user_id in allowed)

    async def broadcast(self, message: dict):
        """Alias for public broadcasts to preserve backwards compatibility for aggregate stats."""
        await self.broadcast_public(message)


ws_manager = ConnectionManager()
app.state.ws_manager = ws_manager  # Injected into routers via request.app.state

# ── Startup Tasks ──────────────────────────────────────────────────────────────

database.init_db()
threading.Thread(target=chatbot.init_chatbot_kb, daemon=True).start()

@app.get("/", tags=["status"])
async def root():
    """Health-check endpoint confirming the API is online."""
    return {
        "status": "online",
        "service": "ResumeAI ATS API",
        "version": "1.0.0",
        "docs": "/docs"
    }

# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(auth_router.router)
app.include_router(jobs_router.router)
app.include_router(applications_router.router)
app.include_router(settings_router.router)

# ── WebSocket Endpoint ─────────────────────────────────────────────────────────

def _is_allowed_ws_origin(origin: str | None) -> bool:
    if not origin:
        return True
    cleaned = origin.strip().rstrip("/")
    if cleaned in origins:
        return True
    if _compiled_origin_regex and _compiled_origin_regex.match(cleaned):
        return True
    return False


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time HR/candidate notifications and public stats.
    - Rejects untrusted Origin headers (code 4003).
    - If a `token` query parameter is supplied, validates the JWT and binds the socket
      to that user's identity (rejecting invalid tokens with code 4001).
    - Anonymous connections without a token only receive aggregate `stats_update` events.
    """
    if not _is_allowed_ws_origin(websocket.headers.get("origin")):
        await websocket.close(code=4003, reason="Forbidden origin")
        return

    token = websocket.query_params.get("token")
    user_id = None
    role = "public"

    if token:
        try:
            user = auth.authenticate_bearer_token(token)
            user_id = user["user_id"]
            role = user["role"]
        except HTTPException:
            await websocket.close(code=4001, reason="Unauthorized")
            return

    await ws_manager.connect(websocket, user_id=user_id, role=role)
    try:
        while True:
            await websocket.receive_text()  # keep-alive / pings
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)

# ── Legacy / Demo Endpoints ────────────────────────────────────────────────────

@app.post("/analyze", tags=["demo"])
async def analyze_resume(
    request: Request,
    resume_file: UploadFile = File(...),
    job_description: str = Form(...),
):
    """
    Legacy single-resume analysis endpoint used by the landing-page demo widget.
    """
    client_ip = request.client.host if request.client else "unknown"
    if not security.rate_limiter.allow("analyze", client_ip, limit=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many analysis requests. Please wait a minute.")

    if not job_description or not job_description.strip():
        raise HTTPException(status_code=400, detail="Job description cannot be empty.")
    if len(job_description) > 20000:
        raise HTTPException(status_code=400, detail="Job description is too long (max 20,000 characters).")

    file_content = await resume_file.read()
    try:
        security.validate_pdf_upload(resume_file.filename, file_content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    os.makedirs(TEMP_DIR, exist_ok=True)
    clean_basename = os.path.basename(resume_file.filename or "resume.pdf")
    temp_path = os.path.join(TEMP_DIR, f"{uuid.uuid4().hex}_{clean_basename}")
    try:
        with open(temp_path, "wb") as buf:
            buf.write(file_content)

        parsed_text = parser.parse_resume(temp_path)
        clean_text = privacy.anonymize_text(parsed_text)
        return await matcher.evaluate_candidate(clean_text, job_description)
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[ANALYZE ERROR] {exc}")
        raise HTTPException(status_code=500, detail="Resume analysis failed. Please try again.")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)


@app.post("/api/chat", tags=["chat"])
async def chat_endpoint(req: ChatRequest, request: Request):
    """
    Chat assistant endpoint for public inquiries about the platform.
    """
    client_ip = request.client.host if request.client else "unknown"
    if not security.rate_limiter.allow("chat", client_ip, limit=20, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many chat requests. Please wait a minute.")

    messages_dict = [{"role": m.role, "content": m.content} for m in req.messages]
    try:
        response_text = await chatbot.generate_response(messages_dict)
    except Exception as exc:
        print(f"[CHAT ERROR] {exc}")
        raise HTTPException(status_code=500, detail="Chat service is temporarily unavailable.")
    return {"response": response_text}


# ── Dev Server ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    # Disable reload in production on Render to save resources and prevent duplicate startups
    is_render = os.getenv("RENDER") == "true"

    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", 8001)),
        reload=not is_render,
    )
