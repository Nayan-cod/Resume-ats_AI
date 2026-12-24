"""
Authentication service: password hashing, JWT creation/decoding, and FastAPI dependencies.
"""
import os
import secrets
import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Depends, Request
from dotenv import load_dotenv

from services import database

load_dotenv()

_COMPROMISED_DEFAULT_SECRET = "ats_super_secret_key_2026_change_in_production"
_IS_PRODUCTION = os.getenv("RENDER") == "true" or os.getenv("ENV") == "production"

_raw_jwt_secret = os.getenv("JWT_SECRET", "").strip()
if not _raw_jwt_secret or _raw_jwt_secret == _COMPROMISED_DEFAULT_SECRET:
    if _IS_PRODUCTION:
        raise RuntimeError(
            "JWT_SECRET must be set to a strong, non-default secret in production."
        )
    print(
        "WARNING: JWT_SECRET is missing or set to the compromised default value. "
        "Using an ephemeral random secret for this local process; set a strong JWT_SECRET in backend/.env."
    )
    JWT_SECRET = secrets.token_urlsafe(48)
else:
    JWT_SECRET = _raw_jwt_secret

_ALLOWED_JWT_ALGORITHMS = frozenset({"HS256"})
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256").strip()
if JWT_ALGORITHM not in _ALLOWED_JWT_ALGORITHMS:
    raise RuntimeError(f"Unsupported JWT_ALGORITHM '{JWT_ALGORITHM}'. Allowed: {sorted(_ALLOWED_JWT_ALGORITHMS)}.")
JWT_EXPIRY_HOURS = 24


def hash_password(password: str) -> str:
    """
    Hash a plain-text password using bcrypt with a random salt.

    @param password: The plain-text password string to hash.
    @returns: The bcrypt-hashed password as a UTF-8 string.
    """
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, hashed: str) -> bool:
    """
    Verify a plain-text password against a stored bcrypt hash.

    @param password: The plain-text password to verify.
    @param hashed: The stored bcrypt hash to compare against.
    @returns: True if the password matches the hash, False otherwise.
    """
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))


def create_token(user_id: int, email: str, role: str) -> str:
    """
    Create a signed JWT token for the given user.

    @param user_id: The user's database primary key.
    @param email: The user's email address (included in payload for convenience).
    @param role: The user's role ('hr' or 'candidate').
    @returns: A signed JWT string valid for JWT_EXPIRY_HOURS hours.
    """
    payload = {
        "user_id": user_id,
        "email": email,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRY_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


_VALID_ROLES = frozenset({"hr", "candidate"})


def decode_token(token: str) -> dict:
    """
    Decode and verify a JWT token, raising HTTPException on failure.

    @param token: The raw JWT string from the Authorization header.
    @returns: The decoded payload dict (user_id, email, role, exp).
    @raises HTTPException 401: If the token is expired, invalid, or wrong purpose.
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")

    if payload.get("purpose") == "password_reset":
        raise HTTPException(status_code=401, detail="Invalid authentication token.")

    user_id = payload.get("user_id")
    role = payload.get("role")
    if not isinstance(user_id, int) or role not in _VALID_ROLES:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")

    return payload


def authenticate_bearer_token(token: str) -> dict:
    """
    Verify a JWT access token and confirm the user still exists in the database.
    Uses the database role as the authoritative source of truth.

    @param token: Raw JWT string.
    @returns: Verified user context dict with user_id, email, role, name.
    @raises HTTPException 401: If token is invalid or user account no longer exists.
    """
    payload = decode_token(token)
    user = database.get_user_by_id(payload["user_id"])
    if not user or user.get("role") not in _VALID_ROLES:
        raise HTTPException(status_code=401, detail="User account no longer active.")

    return {
        "user_id": user["id"],
        "email": user["email"],
        "role": user["role"],
        "name": user["name"],
    }


def extract_bearer_token(request: Request) -> str:
    """Extract the raw Bearer token from the Authorization header or raise 401."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header.")

    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header.")
    return token


def authenticate_request(request: Request) -> dict:
    """
    Authenticate an incoming HTTP request, caching the verified user on request.state.
    """
    cached = getattr(request.state, "current_user", None)
    if cached is not None:
        return cached

    token = extract_bearer_token(request)
    user = authenticate_bearer_token(token)
    request.state.current_user = user
    return user


def get_current_user(request: Request) -> dict:
    """
    FastAPI dependency that extracts and validates the current user from the Authorization header.

    @param request: The incoming HTTP request.
    @returns: Verified user dict with user_id, email, role, and name.
    @raises HTTPException 401: If the Authorization header is missing, malformed, or token is invalid.
    """
    return authenticate_request(request)


def require_roles(*roles: str):
    """
    FastAPI dependency factory that enforces one of the allowed roles for an endpoint.

    @param roles: Allowed role strings ('hr' and/or 'candidate').
    @returns: A dependency callable that validates the current user's role.
    @raises HTTPException 403: If the authenticated user's role is not permitted.
    """
    allowed = frozenset(roles)

    def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user.get("role") not in allowed:
            role_label = "', '".join(sorted(allowed))
            raise HTTPException(status_code=403, detail=f"Access denied. Requires '{role_label}' role.")
        return current_user

    return role_checker


def require_role(role: str):
    """
    FastAPI dependency factory that enforces a specific role for an endpoint.

    @param role: The required role string ('hr' or 'candidate').
    @returns: A dependency callable that validates the current user's role.
    @raises HTTPException 403: If the authenticated user's role does not match.
    """
    return require_roles(role)


def authorize_job_owner(job_id: int, current_user: dict) -> dict:
    """
    Enforce object-level ownership on a job resource.
    Verifies the caller is an HR user and owns the target job.

    @raises HTTPException 403: If caller is not HR or does not own the job.
    @raises HTTPException 404: If the job does not exist.
    """
    if current_user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Access denied. Requires 'hr' role.")

    job = database.get_job_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.get("hr_id") != current_user.get("user_id"):
        raise HTTPException(status_code=403, detail="You don't have permission to access this job.")
    return job


def authorize_application_access(
    app_id: int,
    current_user: dict,
    *,
    require_hr_owner: bool = False,
) -> tuple[dict, dict]:
    """
    Enforce object-level ownership on an application resource.
    - When `require_hr_owner=True`, only the HR who owns the associated job is permitted.
    - Otherwise, either the candidate who submitted the application or the owning HR is permitted.

    @raises HTTPException 403: If the caller lacks permission for this application.
    @raises HTTPException 404: If the application or its parent job does not exist.
    """
    app_details = database.get_application_by_id(app_id)
    if not app_details:
        raise HTTPException(status_code=404, detail="Application not found.")

    job = database.get_job_by_id(app_details["job_id"])
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    role = current_user.get("role")
    user_id = current_user.get("user_id")
    is_owner_hr = role == "hr" and job.get("hr_id") == user_id
    is_owner_candidate = role == "candidate" and app_details.get("user_id") == user_id

    if require_hr_owner:
        if not is_owner_hr:
            raise HTTPException(status_code=403, detail="You don't have permission to modify this application.")
    elif not (is_owner_hr or is_owner_candidate):
        raise HTTPException(status_code=403, detail="You don't have permission to access this application.")

    return app_details, job


def create_reset_token(email: str) -> str:
    """
    Create a secure, signed JWT token for resetting a password.
    Expires in 15 minutes.
    """
    payload = {
        "email": email,
        "purpose": "password_reset",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_reset_token(token: str) -> str:
    """
    Decode and verify a password reset token.
    Returns the associated email.
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("purpose") != "password_reset":
            raise HTTPException(status_code=400, detail="Invalid token purpose.")
        return payload.get("email")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="Reset link has expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Invalid reset link.")

