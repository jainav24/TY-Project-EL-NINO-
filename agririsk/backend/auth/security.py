"""Cryptographic and Authentication Security Utilities for AgriRisk AI.

Implements:
- Argon2id password hashing and verification with constant-time dummy checking.
- Password policy validation (length 10-128, common passwords blocklist, full Unicode).
- Applicant name validation (full Unicode letters/marks including Devanagari).
- Public policy ID generation (AGR-<year>-<6 chars> omitting ambiguous characters).
- Session token generation and SHA-256 hash derivation.
- In-memory rate limiting and lockout on (IP, email) and IP.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import unicodedata
from typing import Dict, Tuple

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, status

from backend.auth.common_passwords import COMMON_PASSWORDS

# Configure Argon2id hasher with documented parameters
# time_cost=2, memory_cost=65536 (64MB), parallelism=1, hash_len=32
hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
)

# Precompute dummy hash at module load so unknown email lookups take constant time
DUMMY_ARGON2_HASH: str = hasher.hash("dummy_fallback_password_timing_check")

# Character set for public policy ID: 31 chars omitting ambiguous 0, 1, I, O, L
PUBLIC_ID_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_password(password: str) -> str:
    """Hash plaintext password using Argon2id."""
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against Argon2id hash in constant time."""
    try:
        return hasher.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def verify_dummy_password(password: str) -> None:
    """Run dummy verification to prevent timing side-channel attacks on unknown emails."""
    try:
        hasher.verify(DUMMY_ARGON2_HASH, password)
    except Exception:
        pass


def validate_password(password: str) -> None:
    """Validate password against length and common password rules.

    Rules:
    - Minimum length: 10 characters
    - Maximum length: 128 characters
    - Must not match common passwords blocklist
    - Full Unicode permitted, no arbitrary character composition rules
    """
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")

    # Check lowercase and exact matches against blocklist
    if password in COMMON_PASSWORDS or password.lower() in COMMON_PASSWORDS:
        raise ValueError(
            "This password is too common or easily guessed. "
            "Please choose a more secure password."
        )


def validate_name(name: str) -> str:
    """Validate and normalize applicant full name.

    Supports:
    - Length: 2 to 80 characters
    - Full Unicode letters and marks (including Devanagari, Marathi, Hindi, Latin)
    - Spaces, dots, hyphens, and apostrophes
    """
    cleaned = name.strip()
    if len(cleaned) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if len(cleaned) > 80:
        raise ValueError("Full name cannot exceed 80 characters.")

    allowed_separators = {' ', '.', '-', "'", '’'}
    has_letter = False
    for ch in cleaned:
        cat = unicodedata.category(ch)
        if cat.startswith('L'):
            has_letter = True
        elif cat.startswith('M') or ch in allowed_separators:
            continue
        else:
            raise ValueError("Full name contains invalid characters.")

    if not has_letter:
        raise ValueError("Full name must contain letters.")

    return cleaned


def generate_public_policy_id(issue_year: int = 2026) -> str:
    """Generate a clean, unambiguous public policy identifier.

    Format: AGR-<year>-<6 chars> (e.g. AGR-2026-K9H3PX)
    Omits ambiguous characters: 0, 1, I, O, L.
    """
    code = "".join(secrets.choice(PUBLIC_ID_ALPHABET) for _ in range(6))
    return f"AGR-{issue_year}-{code}"


def generate_session_token() -> str:
    """Generate a high-entropy random URL-safe session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Derive SHA-256 hex digest of session token for safe database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ── In-Memory Rate Limiter and Account Lockout ────────────────────────────────

# (ip, email.lower()) -> list of failed attempt timestamps
_login_failures: Dict[Tuple[str, str], list[float]] = {}
# ip -> list of failed attempt timestamps across any email
_ip_failures: Dict[str, list[float]] = {}

LOCKOUT_THRESHOLD = 5
LOCKOUT_DURATION_SECONDS = 300  # 5 minutes
IP_THRESHOLD = 20
IP_DURATION_SECONDS = 900  # 15 minutes


def check_rate_limit(ip: str, email: str) -> None:
    """Check if (ip, email) or ip is currently locked out due to excessive failed attempts."""
    now = time.time()
    ip_key = ip
    pair_key = (ip, email.strip().lower())

    # Check pair lockout
    attempts = [t for t in _login_failures.get(pair_key, []) if now - t < LOCKOUT_DURATION_SECONDS]
    _login_failures[pair_key] = attempts
    if len(attempts) >= LOCKOUT_THRESHOLD:
        remaining = int(LOCKOUT_DURATION_SECONDS - (now - attempts[0]))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Too many failed login attempts for this account. "
                f"Please try again in {max(1, remaining)} seconds."
            ),
        )

    # Check IP-wide lockout
    ip_attempts = [t for t in _ip_failures.get(ip_key, []) if now - t < IP_DURATION_SECONDS]
    _ip_failures[ip_key] = ip_attempts
    if len(ip_attempts) >= IP_THRESHOLD:
        remaining = int(IP_DURATION_SECONDS - (now - ip_attempts[0]))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Too many requests from this IP address. "
                f"Please try again in {max(1, remaining)} seconds."
            ),
        )


def record_login_failure(ip: str, email: str) -> None:
    """Record a failed login attempt."""
    now = time.time()
    ip_key = ip
    pair_key = (ip, email.strip().lower())

    attempts = [t for t in _login_failures.get(pair_key, []) if now - t < LOCKOUT_DURATION_SECONDS]
    attempts.append(now)
    _login_failures[pair_key] = attempts

    ip_attempts = [t for t in _ip_failures.get(ip_key, []) if now - t < IP_DURATION_SECONDS]
    ip_attempts.append(now)
    _ip_failures[ip_key] = ip_attempts


def record_login_success(ip: str, email: str) -> None:
    """Clear failed attempts upon successful login."""
    pair_key = (ip, email.strip().lower())
    _login_failures.pop(pair_key, None)
