"""
SMTP settings routes (HR only).
Allows each HR to configure their own outbound mail server for candidate decision emails.
"""
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator

from services import database, auth, security

router = APIRouter(prefix="/api", tags=["settings"])

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class SmtpSettingsRequest(BaseModel):
    smtp_email: str
    smtp_host: str
    smtp_port: int
    smtp_password: str

    @field_validator("smtp_email")
    @classmethod
    def validate_smtp_email(cls, v: str) -> str:
        """Validate that the SMTP sender email is a well-formed address."""
        v = v.strip()
        if not v:
            raise ValueError("SMTP email is required.")
        if not _EMAIL_RE.match(v):
            raise ValueError("SMTP email must be a valid email address.")
        if len(v) > 254:
            raise ValueError("SMTP email is too long (max 254 characters).")
        return v

    @field_validator("smtp_host")
    @classmethod
    def validate_smtp_host(cls, v: str) -> str:
        """Strip and validate the SMTP host length."""
        v = v.strip()
        if not v:
            raise ValueError("SMTP host is required.")
        if len(v) > 253:
            raise ValueError("SMTP host is too long (max 253 characters).")
        return v

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, v: int) -> int:
        """Ensure the port number is within valid TCP range."""
        if not (1 <= v <= 65535):
            raise ValueError("SMTP port must be between 1 and 65535.")
        return v

    @field_validator("smtp_password")
    @classmethod
    def validate_smtp_password(cls, v: str) -> str:
        """Enforce maximum length on the SMTP password to prevent storage abuse."""
        if len(v) > 500:
            raise ValueError("SMTP password is too long (max 500 characters).")
        return v


@router.put("/hr/smtp-settings")
async def update_smtp_settings(
    req: SmtpSettingsRequest,
    current_user: dict = Depends(auth.require_role("hr")),
):
    """
    Save encrypted SMTP configuration for the logged-in HR user.
    The password is AES-256 encrypted via Fernet before storage.

    @param req: SmtpSettingsRequest with host, port, email, and password.
    @param current_user: Injected HR user from auth dependency.
    @returns: Dict with a success message.
    @raises HTTPException 422: If any field fails validation.
    @raises HTTPException 500: If encryption or DB update fails.
    """
    try:
        # If no password is provided (unmodified placeholder), retain the existing saved password
        if not req.smtp_password:
            existing = database.get_hr_smtp(current_user["user_id"])
            if existing and existing.get("encrypted_smtp_password"):
                encrypted_password = existing["encrypted_smtp_password"]
            else:
                raise HTTPException(status_code=400, detail="SMTP password is required.")
        else:
            encrypted_password = security.encrypt_password(req.smtp_password)

        database.update_hr_smtp(
            user_id=current_user["user_id"],
            email=req.smtp_email,
            host=req.smtp_host,
            port=req.smtp_port,
            encrypted_password=encrypted_password,
        )
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[SETTINGS ERROR] Failed to save SMTP for HR {current_user['user_id']}: {exc}")
        raise HTTPException(status_code=500, detail="Failed to save SMTP settings. Please try again.")

    return {"message": "SMTP settings saved successfully."}


@router.get("/hr/smtp-settings")
async def get_smtp_settings(current_user: dict = Depends(auth.require_role("hr"))):
    """
    Retrieve SMTP configuration for the logged-in HR user.
    The password is always redacted in the response — it is never returned in plaintext.

    @param current_user: Injected HR user from auth dependency.
    @returns: Dict with smtp_email, smtp_host, smtp_port, and a redacted smtp_password indicator.
    @raises HTTPException 500: If the database query fails.
    """
    try:
        settings = database.get_hr_smtp(current_user["user_id"])
    except Exception as exc:
        print(f"[SETTINGS ERROR] Failed to fetch SMTP for HR {current_user['user_id']}: {exc}")
        raise HTTPException(status_code=500, detail="Failed to load SMTP settings.")

    if not settings:
        # Return empty defaults so the frontend form populates gracefully
        return {"smtp_email": "", "smtp_host": "", "smtp_port": 587, "smtp_password": ""}

    return {
        "smtp_email": settings.get("smtp_email", ""),
        "smtp_host": settings.get("smtp_host", ""),
        "smtp_port": settings.get("smtp_port", 587),
        # Never return the plaintext or encrypted password — only indicate whether one is set
        "smtp_password": "********" if settings.get("encrypted_smtp_password") else "",
    }


class ProfileUpdateRequest(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty.")
        if len(v) > 100:
            raise ValueError("Name must be 100 characters or fewer.")
        return v


class NotificationUpdateRequest(BaseModel):
    email_alerts: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("New password must be at least 8 characters.")
        if len(v) > 128:
            raise ValueError("New password is too long.")
        return v


class DeactivateAccountRequest(BaseModel):
    password: str


@router.put("/settings/profile")
async def update_profile(
    req: ProfileUpdateRequest,
    current_user: dict = Depends(auth.get_current_user)
):
    """Update user display name."""
    success = database.update_user_profile(current_user["user_id"], req.name)
    if not success:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"message": "Profile updated successfully.", "name": req.name}


@router.put("/settings/notifications")
async def update_notifications(
    req: NotificationUpdateRequest,
    current_user: dict = Depends(auth.get_current_user)
):
    """Update user email alerts notifications setting."""
    success = database.update_user_notifications(current_user["user_id"], req.email_alerts)
    if not success:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"message": "Notification preferences updated successfully.", "email_alerts": req.email_alerts}


@router.put("/settings/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: dict = Depends(auth.get_current_user)
):
    """Verify current password and update it to the new one."""
    user = database.get_user_by_email(current_user["email"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if not auth.verify_password(req.current_password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Incorrect current password.")

    new_hash = auth.hash_password(req.new_password)
    database.update_user_password(current_user["email"], new_hash)
    return {"message": "Password changed successfully."}


@router.delete("/settings/deactivate")
async def deactivate_account(
    req: DeactivateAccountRequest,
    current_user: dict = Depends(auth.get_current_user)
):
    """Verify password and delete the user account."""
    user = database.get_user_by_email(current_user["email"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if not auth.verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Incorrect password. Account deactivation cancelled.")

    database.delete_user(current_user["user_id"])
    return {"message": "Account deactivated successfully."}
