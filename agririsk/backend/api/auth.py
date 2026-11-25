"""Authentication and Account Management API Routes for AgriRisk AI.

Provides:
- User registration with consent recording and strong password policy.
- Secure login with Argon2id constant-time dummy verification and rate limiting.
- Session lifecycle with SHA-256 hashed storage, token rotation, and HttpOnly cookies.
- Self-serve account deletion with password re-authentication and policy anonymization.
- Role-Based Access Control (RBAC) dependencies.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.auth.security import (
    check_rate_limit,
    generate_session_token,
    hash_password,
    hash_session_token,
    record_login_failure,
    record_login_success,
    validate_name,
    validate_password,
    verify_dummy_password,
    verify_password,
)
from backend.config import settings
from backend.pricing.db import get_db
from backend.pricing.models import SessionModel, UserModel

auth_router = APIRouter(prefix="/auth", tags=["Authentication & Accounts"])

SESSION_COOKIE_NAME = "agririsk_session"
SESSION_LIFETIME_DAYS = 7

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


# ── Schemas ──────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    name: str = Field(..., description="Full legal name of the applicant / farmer")
    email: str = Field(..., description="Unique email address")
    password: str = Field(..., description="Account password (min 10 characters)")
    confirm_password: str = Field(..., description="Password confirmation")
    consent: bool = Field(
        ...,
        description="Demo consent acknowledging research simulation nature and demo data storage",
    )
    role: Optional[str] = Field("farmer", description="Account role ('farmer' or 'insurer')")
    age: Optional[int] = Field(None, description="Age (18-100)")
    gender: Optional[str] = Field(None, description="Gender ('Female', 'Male', 'Other', 'Prefer not to say')")
    mobile: Optional[str] = Field(None, description="Indian 10-digit mobile number")
    preferred_language: Optional[str] = Field("en", description="Preferred language ('en', 'hi', 'mr')")
    land_reference: Optional[str] = Field(None, description="Land Gat/Survey reference or tenant declaration")


class LoginRequest(BaseModel):
    email: str = Field(..., description="Registered email address")
    password: str = Field(..., description="Account password")


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., description="Current password for verification")
    confirm: bool = Field(..., description="Explicit confirmation of deletion")


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    created_at: str
    consent_at: str
    consent_text_version: str
    age: Optional[int] = None
    gender: Optional[str] = None
    mobile: Optional[str] = None
    preferred_language: str = "en"
    land_reference: Optional[str] = None
    is_profile_complete: bool = False

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: str = Field(..., description="Required gender ('Female', 'Male', 'Other', 'Prefer not to say')")
    mobile: str = Field(..., description="Required Indian 10-digit mobile number, optional +91 prefix")
    preferred_language: Optional[str] = None
    land_reference: str = Field(..., description="Required land Gat/Survey reference or 'No land record (tenant or shared holding)'")
    consent: Optional[bool] = None


def is_profile_complete(user: Optional[UserModel]) -> bool:
    """Check if user has consent and all required profile fields."""
    if not user:
        return False
    if not user.consent_at:
        return False
    if not user.gender or user.gender not in {"Female", "Male", "Other", "Prefer not to say"}:
        return False
    if not user.mobile or not re.match(r"^[6-9]\d{9}$", user.mobile):
        return False
    if not user.land_reference or not user.land_reference.strip():
        return False
    return True


def normalize_and_validate_mobile(mobile_raw: str) -> str:
    cleaned = (mobile_raw or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Mobile number is required.",
        )
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:].strip()
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:].strip()
    cleaned = re.sub(r"[\s\-]", "", cleaned)
    if not re.match(r"^[6-9]\d{9}$", cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Mobile number must be a valid Indian 10-digit number starting with 6, 7, 8, or 9.",
        )
    return cleaned


def validate_gender(gender_raw: str) -> str:
    cleaned = (gender_raw or "").strip()
    allowed_genders = {"Female", "Male", "Other", "Prefer not to say"}
    if not cleaned or cleaned not in allowed_genders:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Gender is required and must be one of: {', '.join(sorted(allowed_genders))}.",
        )
    return cleaned


def validate_land_reference(land_ref_raw: str) -> str:
    cleaned = (land_ref_raw or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Land reference is required (e.g. Gat/Survey number or 'No land record (tenant or shared holding)').",
        )
    if cleaned != "No land record (tenant or shared holding)" and len(cleaned) > 40:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Land reference cannot exceed 40 characters.",
        )
    import html
    return html.escape(cleaned)


def build_user_response(user: UserModel) -> UserResponse:
    """Build canonical UserResponse with profile completeness status."""
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        created_at=user.created_at.isoformat() if hasattr(user.created_at, "isoformat") else str(user.created_at),
        consent_at=user.consent_at.isoformat() if (user.consent_at and hasattr(user.consent_at, "isoformat")) else str(user.consent_at or ""),
        consent_text_version=user.consent_text_version or "",
        age=user.age,
        gender=user.gender,
        mobile=user.mobile,
        preferred_language=user.preferred_language or "en",
        land_reference=user.land_reference,
        is_profile_complete=is_profile_complete(user),
    )


# ── Helpers & CSRF Protection ────────────────────────────────────────────────

def get_client_ip(request: Request) -> str:
    """Extract client IP, inspecting trusted proxy header if configured."""
    if settings.TRUSTED_IP_HEADER:
        forwarded = request.headers.get(settings.TRUSTED_IP_HEADER)
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "127.0.0.1"


def verify_csrf(request: Request) -> None:
    """CSRF & Origin verification on state-changing requests."""
    # 1. Require application/json content type on POST/PUT/PATCH/DELETE (excluding bodyless /logout)
    content_type = request.headers.get("content-type", "")
    if (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and not request.url.path.endswith("/logout")
        and not content_type.startswith("application/json")
    ):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Content-Type must be application/json.",
        )

    # 2. Origin check against CORS_ORIGINS when Origin header is present
    origin = request.headers.get("origin")
    if origin:
        allowed = (
            settings.CORS_ORIGINS
            if isinstance(settings.CORS_ORIGINS, list)
            else [settings.CORS_ORIGINS]
        )
        # Normalize origin (remove trailing slash)
        clean_origin = origin.rstrip("/")
        allowed_normalized = [a.rstrip("/") for a in allowed]
        if clean_origin not in allowed_normalized and not any(
            clean_origin.startswith("http://localhost:") or clean_origin.startswith("http://127.0.0.1:")
            for _ in [1]
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted Origin header.",
            )


def set_session_cookie(response: Response, raw_token: str) -> None:
    """Set secure HttpOnly SameSite=Lax session cookie."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=SESSION_LIFETIME_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=False,  # Allow dev environment on HTTP
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Remove session cookie."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
    )


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[UserModel]:
    """Retrieve currently authenticated user from Authorization header or session cookie."""
    raw_token = None
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()

    if not raw_token:
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    if not raw_token:
        return None

    hashed = hash_session_token(raw_token)
    session_obj = db.query(SessionModel).filter(SessionModel.id == hashed).first()
    if not session_obj:
        return None

    now_utc = datetime.now(timezone.utc)
    # Handle timezone-aware or naive datetimes from SQLite
    expires = session_obj.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if expires < now_utc:
        # Expired session; purge
        db.delete(session_obj)
        db.commit()
        return None

    return session_obj.user


def get_current_user(
    user: Optional[UserModel] = Depends(get_current_user_optional),
) -> UserModel:
    """Enforce authentication; raises 401 if unauthenticated."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_role(required_role: str):
    """Dependency factory checking user role."""
    def _role_checker(user: UserModel = Depends(get_current_user)) -> UserModel:
        if user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to {required_role} role.",
            )
        return user
    return _role_checker


# ── Routes ───────────────────────────────────────────────────────────────────

@auth_router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New Applicant / Farmer Account",
)
def register_user(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    verify_csrf(request)

    # 1. Validate demo consent
    if not payload.consent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Consent to demo terms is required to create an account.",
        )

    # 2. Validate applicant name
    try:
        clean_name = validate_name(payload.name)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )

    # 3. Validate email
    clean_email = payload.email.strip().lower()
    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid email address.",
        )

    # 4. Validate password confirmation and security policy
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Passwords do not match.",
        )
    try:
        validate_password(payload.password)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )

    # 5. Check duplicate email with anti-enumeration generic message
    existing = db.query(UserModel).filter(UserModel.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not create account with these details.",
        )

    clean_age = None
    if payload.age is not None:
        if payload.age < 18 or payload.age > 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Age must be between 18 and 100.",
            )
        clean_age = payload.age

    clean_gender = None
    if payload.gender:
        clean_gender = validate_gender(payload.gender)

    clean_mobile = None
    if payload.mobile:
        clean_mobile = normalize_and_validate_mobile(payload.mobile)

    mapped_lang = "en"
    if payload.preferred_language:
        lang_map = {"English": "en", "Hindi": "hi", "Marathi": "mr"}
        mapped_lang = lang_map.get(payload.preferred_language, payload.preferred_language)
        if mapped_lang not in {"en", "hi", "mr"}:
            mapped_lang = "en"

    clean_land_ref = None
    if payload.land_reference:
        clean_land_ref = validate_land_reference(payload.land_reference)

    # 6. Hash password and persist user
    pwd_hash = hash_password(payload.password)
    role_val = "insurer" if payload.role == "insurer" else "farmer"

    user = UserModel(
        name=clean_name,
        email=clean_email,
        password_hash=pwd_hash,
        role=role_val,
        consent_at=datetime.now(timezone.utc),
        consent_text_version="v1.0",
        age=clean_age,
        gender=clean_gender,
        mobile=clean_mobile,
        preferred_language=mapped_lang,
        land_reference=clean_land_ref,
    )
    db.add(user)
    db.flush()  # Generates user.id

    # 7. Establish session
    raw_token = generate_session_token()
    session_obj = SessionModel(
        id=hash_session_token(raw_token),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=SESSION_LIFETIME_DAYS),
        ip_address=get_client_ip(request),
    )
    db.add(session_obj)
    db.commit()
    db.refresh(user)

    set_session_cookie(response, raw_token)

    return build_user_response(user)


@auth_router.post(
    "/login",
    response_model=UserResponse,
    summary="Sign In with Email and Password",
)
def login_user(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    verify_csrf(request)

    ip = get_client_ip(request)
    clean_email = payload.email.strip().lower()

    # Rate limiting & lockout check
    check_rate_limit(ip, clean_email)

    user = db.query(UserModel).filter(UserModel.email == clean_email).first()

    if not user:
        # Constant-time dummy verification on unknown email to prevent timing enumeration
        verify_dummy_password(payload.password)
        record_login_failure(ip, clean_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    if not verify_password(payload.password, user.password_hash):
        record_login_failure(ip, clean_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    # Success: clear lockout counters and rotate session
    record_login_success(ip, clean_email)

    raw_token = generate_session_token()
    session_obj = SessionModel(
        id=hash_session_token(raw_token),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=SESSION_LIFETIME_DAYS),
        ip_address=ip,
    )
    db.add(session_obj)
    db.commit()

    set_session_cookie(response, raw_token)

    return build_user_response(user)


@auth_router.post(
    "/demo",
    response_model=UserResponse,
    summary="One-Click Demo Farmer Sign In",
)
def demo_login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserResponse:
    verify_csrf(request)
    demo_email = "demo.farmer@agririsk.ai"
    user = db.query(UserModel).filter(UserModel.email == demo_email).first()
    if not user:
        user = UserModel(
            name="Tukaram Shinde (Demo)",
            email=demo_email,
            password_hash=hash_password("DemoFarmer123!"),
            role="farmer",
            created_at=datetime.now(timezone.utc),
            consent_at=datetime.now(timezone.utc),
            consent_text_version="v1.0",
            age=45,
            gender="Male",
            mobile="9876543210",
            preferred_language="en",
            land_reference="Gat No 142/B",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    raw_token = generate_session_token()
    session_obj = SessionModel(
        id=hash_session_token(raw_token),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=SESSION_LIFETIME_DAYS),
        ip_address=get_client_ip(request),
    )
    db.add(session_obj)
    db.commit()

    set_session_cookie(response, raw_token)
    return build_user_response(user)


@auth_router.post(
    "/logout",
    summary="Sign Out of Current Session",
)
def logout_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    verify_csrf(request)

    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        auth_header = request.headers.get("authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            raw_token = auth_header[7:].strip()

    if raw_token:
        hashed = hash_session_token(raw_token)
        db.query(SessionModel).filter(SessionModel.id == hashed).delete()
        db.commit()

    clear_session_cookie(response)
    return {"status": "logged_out"}


@auth_router.get(
    "/session",
    summary="Check Current Session Status",
)
def get_session_status(user: Optional[UserModel] = Depends(get_current_user_optional)) -> dict:
    """Return session authentication status without throwing 401 when anonymous."""
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": build_user_response(user)}


@auth_router.get(
    "/me",
    response_model=UserResponse,
    summary="Get Authenticated User Profile",
)
def get_me(user: UserModel = Depends(get_current_user)) -> UserResponse:
    return build_user_response(user)


@auth_router.get(
    "/profile",
    response_model=UserResponse,
    summary="Get Current User Profile",
)
def get_profile(user: UserModel = Depends(get_current_user)) -> UserResponse:
    return get_me(user)


@auth_router.put(
    "/profile",
    response_model=UserResponse,
    summary="Update Current User Profile",
)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    verify_csrf(request)

    # Attach to current db session if needed
    db_user = db.query(UserModel).filter(UserModel.id == user.id).first()
    if not db_user:
        db_user = user
        db.add(db_user)

    if payload.name is not None:
        try:
            clean_name = validate_name(payload.name)
            db_user.name = clean_name
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(e),
            )

    if payload.age is not None:
        if payload.age < 18 or payload.age > 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Age must be between 18 and 100.",
            )
        db_user.age = payload.age

    # Gender (required)
    db_user.gender = validate_gender(payload.gender)

    # Mobile (required, Indian 10-digit, strip optional +91)
    db_user.mobile = normalize_and_validate_mobile(payload.mobile)

    if payload.preferred_language is not None:
        allowed_langs = {"en", "hi", "mr", "English", "Hindi", "Marathi"}
        lang_map = {"English": "en", "Hindi": "hi", "Marathi": "mr"}
        mapped_lang = lang_map.get(payload.preferred_language, payload.preferred_language)
        if mapped_lang not in {"en", "hi", "mr"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Preferred language must be English, Hindi, or Marathi.",
            )
        db_user.preferred_language = mapped_lang

    # Land reference (required, max 40 chars, escaped)
    db_user.land_reference = validate_land_reference(payload.land_reference)

    if payload.consent is not None:
        if not payload.consent:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Consent to demo terms is required.",
            )
        db_user.consent_at = datetime.now(timezone.utc)
        db_user.consent_text_version = "v1.0"

    db.commit()
    db.refresh(db_user)

    return build_user_response(db_user)


@auth_router.delete(
    "/me",
    summary="Delete Demo Account and Anonymise Associated Policies",
)
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    verify_csrf(request)

    if not payload.confirm:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Explicit confirmation is required to delete your account.",
        )

    # Re-authenticate password before destructive action
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Account deletion aborted.",
        )

    # Anonymise policies associated with this user
    from backend.pricing.models import PolicyModel
    db.query(PolicyModel).filter(PolicyModel.user_id == user.id).update(
        {PolicyModel.user_id: None},
        synchronize_session="fetch",
    )

    # Delete all user sessions and user record
    db.query(SessionModel).filter(SessionModel.user_id == user.id).delete()
    db.delete(user)
    db.commit()

    clear_session_cookie(response)
    return {"status": "account_deleted"}
