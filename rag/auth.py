"""Authentication, scrypt password hashing, 12h HS256 JWT, brute-force lockout, and RBAC."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any

from .db import Database, utc_now_iso

VALID_ROLES = frozenset({"student", "teacher", "admin"})
LANG_ALIASES = {
    "en": "en",
    "english": "en",
    "anglais": "en",
    "rw": "rw",
    "kin": "rw",
    "kinyarwanda": "rw",
    "ikinyarwanda": "rw",
    "fr": "fr",
    "french": "fr",
    "français": "fr",
    "francais": "fr",
}

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_SALT_BYTES = 16
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 64 * 1024 * 1024
MAX_PASSWORD_LENGTH = 256

MAX_JWT_HOURS = 12
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 15 * 60

_USER_COLUMNS = (
    "id, username, email_optional, role, preferred_lang, is_active, token_version, created_at"
)


class AuthError(Exception):
    """Domain error for authentication, validation, lockout, and RBAC failures."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.detail = message
        self.status_code = status_code


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not segment or not isinstance(segment, str):
        raise AuthError("Invalid token encoding.", status_code=401)
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment.encode("ascii") + padding.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise AuthError("Invalid token encoding.", status_code=401) from exc


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_username(username: str) -> str:
    """Validate and trim pseudonym username (3-32 chars [A-Za-z0-9_.-])."""
    cleaned = username.strip() if isinstance(username, str) else ""
    if not USERNAME_RE.fullmatch(cleaned) or ".." in cleaned:
        raise AuthError(
            "Username must be 3-32 characters using letters, digits, '_', '-', or '.' (no '..').",
            status_code=400,
        )
    return cleaned


def normalize_preferred_lang(lang: str | None) -> str:
    """Normalize language code to 'en', 'rw', or 'fr'."""
    if lang is None or not str(lang).strip():
        return "en"
    key = str(lang).strip().lower()
    normalized = LANG_ALIASES.get(key)
    if normalized is None:
        raise AuthError("Unsupported preferred_lang. Choose 'en', 'rw', or 'fr'.", status_code=400)
    return normalized


def validate_optional_email(email: str | None) -> str | None:
    """Validate optional email without requiring one for pseudonym accounts."""
    if email is None:
        return None
    cleaned = str(email).strip()
    if not cleaned:
        return None
    if len(cleaned) > 254 or not EMAIL_RE.fullmatch(cleaned):
        raise AuthError("Invalid email address format.", status_code=400)
    return cleaned


def validate_password_strength(password: str) -> str | None:
    """Return an error string if weak, or None when password meets policy (>=8 chars, letter+digit+symbol)."""
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters long and include a letter, a digit, and a symbol."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    has_symbol = any(not ch.isalnum() and not ch.isspace() for ch in password)
    if not (has_letter and has_digit and has_symbol):
        return "Password must include at least one letter, one digit, and one symbol."
    return None


def hash_password(password: str) -> str:
    """Hash password with stdlib hashlib.scrypt (N=16384, r=8, p=1) and 16-byte random salt."""
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError("Password must be a non-empty string up to 256 characters.")
    salt = secrets.token_bytes(SCRYPT_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=SCRYPT_MAXMEM,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify password against stored scrypt hash using constant-time hmac.compare_digest."""
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LENGTH or not isinstance(stored, str):
        return False
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
    except ValueError:
        return False

    if not (1 <= n <= 65536 and 1 <= r <= 16 and 1 <= p <= 8 and len(salt) >= 8 and len(expected) in (32, 64)):
        return False

    try:
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
            maxmem=SCRYPT_MAXMEM,
        )
    except ValueError:
        return False
    return hmac.compare_digest(derived, expected)


def create_jwt(
    user_id: int,
    username: str,
    role: str,
    token_version: int,
    secret: str,
    expires_hours: int = 12,
    now_ts: int | None = None,
) -> str:
    """Create an HS256 JWT strictly clamped to 1..12 hours."""
    if not isinstance(secret, str) or not secret:
        raise AuthError("JWT secret is not configured.", status_code=500)
    if role not in VALID_ROLES:
        raise AuthError("Invalid user role.", status_code=400)

    clamped_hours = min(max(1, int(expires_hours)), MAX_JWT_HOURS)
    iat = int(time.time()) if now_ts is None else int(now_ts)
    exp = iat + clamped_hours * 3600

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(int(user_id)),
        "user_id": int(user_id),
        "username": username,
        "role": role,
        "token_version": int(token_version),
        "iat": iat,
        "exp": exp,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_jwt(token: str, secret: str, now_ts: int | None = None) -> dict[str, Any]:
    """Verify HS256 signature, expiry (exp > now), and max 12h lifetime (exp - iat <= 12h)."""
    if not isinstance(token, str) or not isinstance(secret, str) or not secret:
        raise AuthError("Invalid authentication token.", status_code=401)
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise AuthError("Malformed authentication token.", status_code=401)

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthError("Invalid token header.", status_code=401) from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise AuthError("Unsupported token algorithm.", status_code=401)
    if header.get("typ") not in (None, "JWT"):
        raise AuthError("Invalid token type.", status_code=401)

    try:
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        actual_sig_b64 = sig_b64.encode("ascii")
    except UnicodeEncodeError as exc:
        raise AuthError("Invalid token encoding.", status_code=401) from exc

    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    expected_sig_b64 = _b64url_encode(expected_sig).encode("ascii")
    if not hmac.compare_digest(actual_sig_b64, expected_sig_b64):
        raise AuthError("Invalid token signature.", status_code=401)

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthError("Invalid token payload.", status_code=401) from exc

    if not isinstance(payload, dict):
        raise AuthError("Invalid token payload.", status_code=401)

    iat = payload.get("iat")
    exp = payload.get("exp")
    user_id = payload.get("user_id")
    token_version = payload.get("token_version")
    username = payload.get("username")
    role = payload.get("role")

    if not (_is_strict_int(iat) and _is_strict_int(exp) and _is_strict_int(user_id) and _is_strict_int(token_version)):
        raise AuthError("Invalid token claims.", status_code=401)
    if not isinstance(username, str) or not username or role not in VALID_ROLES:
        raise AuthError("Invalid token claims.", status_code=401)
    if exp <= iat or (exp - iat) > MAX_JWT_HOURS * 3600:
        raise AuthError("Token lifetime exceeds 12-hour limit.", status_code=401)

    now = int(time.time()) if now_ts is None else int(now_ts)
    if now >= exp:
        raise AuthError("Authentication token has expired.", status_code=401)

    return payload


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "email_optional": row.get("email_optional"),
        "role": row["role"],
        "preferred_lang": row["preferred_lang"],
        "is_active": bool(row["is_active"]),
        "token_version": int(row["token_version"]),
        "created_at": row["created_at"],
    }


class AuthService:
    """User registration, login with brute-force lockout, 12h JWT auth, and admin RBAC."""

    def __init__(self, db: Database, jwt_secret: str, expires_hours: int = 12):
        if not isinstance(jwt_secret, str) or not jwt_secret:
            raise ValueError("jwt_secret must be a non-empty string.")
        self.db = db
        self.jwt_secret = jwt_secret
        self.expires_hours = min(max(1, int(expires_hours)), MAX_JWT_HOURS)

    def _create_user(
        self,
        *,
        username: str,
        password: str,
        role: str,
        preferred_lang: str,
        email: str | None,
    ) -> dict[str, Any]:
        clean_username = validate_username(username)
        pw_error = validate_password_strength(password)
        if pw_error is not None:
            raise AuthError(pw_error, status_code=400)
        if role not in VALID_ROLES:
            raise AuthError("Invalid role. Allowed roles: student, teacher, admin.", status_code=400)
        clean_lang = normalize_preferred_lang(preferred_lang)
        clean_email = validate_optional_email(email)

        existing = self.db.fetchone(
            "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
            (clean_username,),
        )
        if existing is not None:
            raise AuthError("Username is already taken.", status_code=409)

        pw_hash = hash_password(password)
        created_at = utc_now_iso()
        try:
            user_id = self.db.insert(
                "INSERT INTO users (username, email_optional, password_hash, role, preferred_lang, is_active, token_version, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (clean_username, clean_email, pw_hash, role, clean_lang, 1, 1, created_at),
            )
        except Exception as exc:
            if self.db.is_integrity_error(exc):
                raise AuthError("Username is already taken.", status_code=409) from exc
            raise

        created = self.db.fetchone(f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?", (user_id,))
        if created is None:
            raise RuntimeError("Inserted user could not be loaded.")
        return _public_user(created)

    def register_student(
        self,
        username: str,
        password: str,
        preferred_lang: str = "en",
        email: str | None = None,
    ) -> dict[str, Any]:
        """Register a student pseudonym account, always forcing role='student'."""
        return self._create_user(
            username=username,
            password=password,
            role="student",
            preferred_lang=preferred_lang,
            email=email,
        )

    def create_user_admin(
        self,
        username: str,
        password: str,
        role: str = "teacher",
        preferred_lang: str = "en",
        email: str | None = None,
    ) -> dict[str, Any]:
        """Create a user with an explicit role (student, teacher, or admin)."""
        return self._create_user(
            username=username,
            password=password,
            role=role,
            preferred_lang=preferred_lang,
            email=email,
        )

    def issue_token(self, user: dict[str, Any], now_ts: int | None = None) -> str:
        """Issue a 12h max HS256 JWT for an existing user dict."""
        return create_jwt(
            user_id=int(user["id"]),
            username=user["username"],
            role=user["role"],
            token_version=int(user.get("token_version", 1)),
            secret=self.jwt_secret,
            expires_hours=self.expires_hours,
            now_ts=now_ts,
        )

    def login(self, username: str, password: str, client_ip: str = "unknown", now_ts: int | None = None) -> dict[str, Any]:
        """Authenticate username + password with 5-attempt/15-min brute-force lockout."""
        uname = username.strip() if isinstance(username, str) else ""
        if not uname:
            raise AuthError("Username and password are required.", status_code=400)
        if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LENGTH:
            raise AuthError("Invalid username or password.", status_code=401)

        uname_key = uname.lower()
        ip_key = (client_ip or "unknown").strip() or "unknown"
        now = int(time.time()) if now_ts is None else int(now_ts)
        cutoff = now - LOCKOUT_WINDOW_SECONDS

        last_success = self.db.fetchone(
            "SELECT MAX(id) AS max_id FROM login_attempts "
            "WHERE username = ? AND success = 1 AND attempted_at >= ?",
            (uname_key, cutoff),
        )
        min_fail_id = int(last_success["max_id"]) if last_success and last_success["max_id"] is not None else 0
        fail_row = self.db.fetchone(
            "SELECT COUNT(*) AS cnt FROM login_attempts "
            "WHERE username = ? AND success = 0 AND attempted_at >= ? AND id > ?",
            (uname_key, cutoff, min_fail_id),
        )
        recent_failures = int(fail_row["cnt"]) if fail_row else 0
        if recent_failures >= MAX_FAILED_ATTEMPTS:
            raise AuthError(
                "Account temporarily locked due to too many failed login attempts. Try again in 15 minutes.",
                status_code=429,
            )

        user_row = self.db.fetchone(
            f"SELECT {_USER_COLUMNS}, password_hash FROM users WHERE LOWER(username) = LOWER(?)",
            (uname,),
        )
        if user_row is None:
            # Equalize scrypt cost so timing does not leak username existence.
            hashlib.scrypt(
                password.encode("utf-8"),
                salt=b"atelia-dummy-slt",
                n=SCRYPT_N,
                r=SCRYPT_R,
                p=SCRYPT_P,
                dklen=SCRYPT_DKLEN,
                maxmem=SCRYPT_MAXMEM,
            )
            self.db.insert(
                "INSERT INTO login_attempts (username, client_ip, success, attempted_at) VALUES (?, ?, ?, ?)",
                (uname_key, ip_key, 0, now),
            )
            raise AuthError("Invalid username or password.", status_code=401)

        if not verify_password(password, user_row["password_hash"]):
            self.db.insert(
                "INSERT INTO login_attempts (username, client_ip, success, attempted_at) VALUES (?, ?, ?, ?)",
                (uname_key, ip_key, 0, now),
            )
            raise AuthError("Invalid username or password.", status_code=401)

        if not bool(user_row["is_active"]):
            raise AuthError("Account is disabled.", status_code=403)

        self.db.insert(
            "INSERT INTO login_attempts (username, client_ip, success, attempted_at) VALUES (?, ?, ?, ?)",
            (uname_key, ip_key, 1, now),
        )
        user = _public_user(user_row)
        token = self.issue_token(user, now_ts=now)
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": self.expires_hours * 3600,
            "user": user,
        }

    def logout(self, user_id: int) -> None:
        """Invalidate all previously issued JWTs for user_id by bumping token_version."""
        updated = self.db.execute(
            "UPDATE users SET token_version = token_version + 1 WHERE id = ?",
            (int(user_id),),
        )
        if updated == 0:
            raise AuthError("User not found.", status_code=404)

    def authenticate(self, token: str, now_ts: int | None = None) -> dict[str, Any]:
        """Validate JWT and verify active status and current token_version in DB."""
        payload = decode_jwt(token, self.jwt_secret, now_ts=now_ts)
        row = self.db.fetchone(
            f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?",
            (int(payload["user_id"]),),
        )
        if row is None:
            raise AuthError("Invalid authentication token.", status_code=401)
        if not bool(row["is_active"]):
            raise AuthError("Account is disabled.", status_code=403)
        if int(row["token_version"]) != int(payload["token_version"]):
            raise AuthError("Authentication token has been revoked.", status_code=401)
        return _public_user(row)

    def update_user_role(
        self,
        user_id: int,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        """Update role and/or active status for a user atomically, revoking prior tokens on privilege/status change."""
        if role is not None and role not in VALID_ROLES:
            raise AuthError("Invalid role. Allowed roles: student, teacher, admin.", status_code=400)

        with self.db.transaction():
            existing = self.db.fetchone(f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?", (int(user_id),))
            if existing is None:
                raise AuthError("User not found.", status_code=404)

            new_role = role if role is not None else existing["role"]
            new_active = (1 if is_active else 0) if is_active is not None else int(existing["is_active"])
            bump_increment = 1 if (new_role != existing["role"]) or (new_active == 0 and bool(existing["is_active"])) else 0

            self.db.execute(
                "UPDATE users SET role = ?, is_active = ?, token_version = token_version + ? WHERE id = ?",
                (new_role, new_active, bump_increment, int(user_id)),
            )
            updated = self.db.fetchone(f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?", (int(user_id),))
            assert updated is not None
            return _public_user(updated)

    def list_users(self) -> list[dict[str, Any]]:
        """List all users without ever exposing password hashes."""
        rows = self.db.fetchall(f"SELECT {_USER_COLUMNS} FROM users ORDER BY id ASC")
        return [_public_user(row) for row in rows]
