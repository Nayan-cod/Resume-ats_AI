"""
Security service: symmetric encryption/decryption of sensitive values (e.g., SMTP passwords)
using the Fernet (AES-256-CBC + HMAC) scheme from the cryptography library.
"""
import os
import re
import time
import socket
import base64
import hashlib
import ipaddress
import threading
from collections import deque
from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv()

_IS_PRODUCTION = os.getenv("RENDER") == "true" or os.getenv("ENV") == "production"
MAX_RESUME_SIZE_BYTES = 5 * 1024 * 1024
ALLOWED_SMTP_PORTS = frozenset({25, 465, 587, 2525})
_HOSTNAME_CHARS_RE = re.compile(r"^[a-zA-Z0-9.-]+$")


def validate_pdf_upload(filename: str | None, content: bytes) -> None:
    """Validate uploaded PDF extension, size cap, and `%PDF-` magic-byte header."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise ValueError("Only PDF files are accepted.")
    if len(content) > MAX_RESUME_SIZE_BYTES:
        raise ValueError("Resume file is too large. Maximum allowed size is 5 MB.")
    if not content.startswith(b"%PDF-"):
        raise ValueError("Uploaded file is not a valid PDF document.")


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_smtp_host(host: str) -> str:
    """
    Validate an HR-supplied SMTP hostname or IP against SSRF targets
    (loopback, private RFC1918, link-local, metadata, multicast, reserved).
    """
    host = host.strip().lower()
    if not host or len(host) > 253 or not _HOSTNAME_CHARS_RE.match(host):
        raise ValueError("Invalid SMTP host.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("SMTP host is not allowed.")

    # Direct IP literal check
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_forbidden_ip(ip_obj):
            raise ValueError("SMTP host IP address is not allowed.")
        return host

    # Resolve DNS if reachable and reject any private/internal target IP
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError("SMTP host could not be resolved.")

    for info in infos:
        resolved_ip = ipaddress.ip_address(info[4][0])
        if _is_forbidden_ip(resolved_ip):
            raise ValueError("SMTP host resolves to a disallowed internal IP address.")
    return host


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (bucket, client_ip)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def allow(self, bucket: str, client_id: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_id or "unknown")
        with self._lock:
            dq = self._hits.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()

# Read SMTP_ENCRYPTION_KEY from env; in local dev only, derive from JWT_SECRET or generate an ephemeral key.
encryption_key = os.getenv("SMTP_ENCRYPTION_KEY", "").strip()
if not encryption_key:
    if _IS_PRODUCTION:
        raise RuntimeError("SMTP_ENCRYPTION_KEY must be explicitly configured in production.")
    from services import auth as _auth

    key_bytes = hashlib.sha256(_auth.JWT_SECRET.encode()).digest()
    encryption_key = base64.urlsafe_b64encode(key_bytes).decode()
    print(
        "WARNING: SMTP_ENCRYPTION_KEY is not configured in .env. "
        "Derived a local fallback key for development only. Set SMTP_ENCRYPTION_KEY explicitly in production."
    )

fernet = Fernet(encryption_key.encode())


def encrypt_password(plain_text: str) -> str:
    """
    Encrypt a plain-text string using Fernet AES-256 symmetric encryption.

    @param plain_text: The raw string to encrypt (e.g., an SMTP app password).
    @returns: URL-safe base64-encoded ciphertext string, or empty string if input is empty.
    """
    if not plain_text:
        return ""
    return fernet.encrypt(plain_text.encode()).decode()


def decrypt_password(cipher_text: str) -> str:
    """
    Decrypt a Fernet-encrypted ciphertext string back to plain text.

    @param cipher_text: The encrypted string previously produced by encrypt_password().
    @returns: The original plain-text string, or empty string if input is empty.
    @raises ValueError: If the cipher_text is corrupted, tampered with, or encrypted with a different key.
    """
    if not cipher_text:
        return ""
    try:
        return fernet.decrypt(cipher_text.encode()).decode()
    except InvalidToken as exc:
        # Calculate a short hash of the key used to help diagnose key mismatch
        key_hash = hashlib.sha256(encryption_key.encode()).hexdigest()[:8]
        print(f"[SECURITY DECRYPTION FAILURE] Fernet decryption failed. "
              f"Active SMTP_ENCRYPTION_KEY (sha256 prefix): {key_hash}. "
              f"Ciphertext length: {len(cipher_text)}. Error: {exc}")
        # This typically means the encryption key has changed or the ciphertext is corrupted.
        # Re-raise as ValueError so callers can handle it without importing cryptography internals.
        raise ValueError(
            "Failed to decrypt stored SMTP password. The encryption key may have changed. "
            "Please re-save your SMTP settings in the dashboard."
        ) from exc
