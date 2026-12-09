"""Tests for SQLite/Postgres DB adapter, scrypt + 12h HS256 JWT auth, RBAC, lockout, and demo seeding."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from rag.auth import (
    AuthError,
    AuthService,
    create_jwt,
    decode_jwt,
    hash_password,
    validate_password_strength,
    verify_password,
)
from rag.db import Database


SECRET = "test-secret-key-32-chars-minimum!!"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def test_register_forces_student_role_and_rejects_weak_password(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)

    with pytest.raises(AuthError):
        auth.register_student("jean_s6", "weak")

    with pytest.raises(AuthError):
        auth.register_student("ab", "Physics#2026")

    with pytest.raises(AuthError):
        auth.register_student("bad user!", "Physics#2026")

    with pytest.raises(AuthError):
        auth.register_student("jean_s6", "Physics#2026", preferred_lang="xx")

    user = auth.register_student("jean_s6", "Physics#2026", preferred_lang="rw")
    assert user["role"] == "student"
    assert user["username"] == "jean_s6"
    assert user["preferred_lang"] == "rw"
    assert "password_hash" not in user

    with pytest.raises(AuthError) as dup_exc:
        auth.register_student("JEAN_S6", "Physics#2026")
    assert dup_exc.value.status_code == 409


def test_scrypt_password_policy_and_verification():
    assert validate_password_strength("short1!") is not None
    assert validate_password_strength("NoDigits!") is not None
    assert validate_password_strength("NoSymbol123") is not None
    assert validate_password_strength("12345678!") is not None
    assert validate_password_strength("Physics#2026") is None

    h1 = hash_password("Physics#2026")
    h2 = hash_password("Physics#2026")
    assert h1.startswith("scrypt$16384$8$1$")
    assert h1 != h2
    assert verify_password("Physics#2026", h1) is True
    assert verify_password("WrongPass#2026", h1) is False
    assert verify_password("Physics#2026", "bad$hash") is False


def test_jwt_expires_at_12h_and_revokes_on_logout(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    auth.register_student("aline_rw", "Atom$1234")
    res = auth.login("aline_rw", "Atom$1234", client_ip="127.0.0.1")

    now = int(time.time())
    payload = decode_jwt(res["access_token"], SECRET, now_ts=now)
    assert payload["exp"] - payload["iat"] == 12 * 3600
    assert payload["role"] == "student"
    assert payload["username"] == "aline_rw"

    with pytest.raises(AuthError):
        decode_jwt(res["access_token"], SECRET, now_ts=payload["exp"])

    with pytest.raises(AuthError):
        decode_jwt(res["access_token"], SECRET, now_ts=payload["exp"] + 1)

    # Active token authenticates before logout
    authed = auth.authenticate(res["access_token"])
    assert authed["id"] == res["user"]["id"]
    assert "password_hash" not in authed

    # Logout increments token_version and immediately revokes token
    auth.logout(res["user"]["id"])
    with pytest.raises(AuthError):
        auth.authenticate(res["access_token"])


def test_jwt_clamps_to_12h_and_rejects_forged_or_overlong_tokens():
    base_ts = 1_700_000_000
    tok_clamped = create_jwt(1, "u1", "student", 1, SECRET, expires_hours=72, now_ts=base_ts)
    decoded = decode_jwt(tok_clamped, SECRET, now_ts=base_ts + 10)
    assert decoded["exp"] - decoded["iat"] == 12 * 3600

    tok_min = create_jwt(1, "u1", "student", 1, SECRET, expires_hours=0, now_ts=base_ts)
    assert decode_jwt(tok_min, SECRET, now_ts=base_ts)["exp"] - base_ts == 3600

    # Reject wrong secret / tampered / malformed / non-ASCII tokens
    with pytest.raises(AuthError):
        decode_jwt(tok_clamped, "wrong-secret-key-at-least-32-chars!!", now_ts=base_ts)
    with pytest.raises(AuthError):
        decode_jwt("not-a-jwt", SECRET, now_ts=base_ts)
    with pytest.raises(AuthError):
        decode_jwt(f"{_b64url(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())}.ééé.sig", SECRET, now_ts=base_ts)

    # Reject alg=none
    none_header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    body = _b64url(json.dumps({
        "sub": "1",
        "user_id": 1,
        "username": "u1",
        "role": "admin",
        "token_version": 1,
        "iat": base_ts,
        "exp": base_ts + 3600,
    }).encode())
    with pytest.raises(AuthError):
        decode_jwt(f"{none_header}.{body}.", SECRET, now_ts=base_ts)

    # Reject validly signed token claiming > 12h lifetime
    hs_header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    long_body = _b64url(json.dumps({
        "sub": "1",
        "user_id": 1,
        "username": "u1",
        "role": "student",
        "token_version": 1,
        "iat": base_ts,
        "exp": base_ts + 13 * 3600,
    }).encode())
    signing_input = f"{hs_header}.{long_body}".encode("ascii")
    sig = _b64url(hmac.new(SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest())
    with pytest.raises(AuthError):
        decode_jwt(f"{hs_header}.{long_body}.{sig}", SECRET, now_ts=base_ts)


def test_brute_force_lockout_after_5_failures_and_unlock_after_15m(tmp_path, monkeypatch):
    clock = {"now": 1_700_000_000}
    monkeypatch.setattr(time, "time", lambda: float(clock["now"]))

    db = Database(tmp_path / "test.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    auth.register_student("eric_s6", "Wave@9876")

    for i in range(5):
        clock["now"] += 10
        with pytest.raises(AuthError) as exc:
            auth.login("eric_s6", "WrongPass1!", client_ip="1.2.3.4")
        assert exc.value.status_code == 401

    with pytest.raises(AuthError, match="temporarily locked|verrouill") as lock_exc:
        auth.login("eric_s6", "Wave@9876", client_ip="1.2.3.4")
    assert lock_exc.value.status_code == 429

    # Still locked 14 minutes later, unlocked after > 15 minutes
    clock["now"] += 14 * 60
    with pytest.raises(AuthError, match="temporarily locked|verrouill"):
        auth.login("eric_s6", "Wave@9876", client_ip="1.2.3.4")

    clock["now"] += 120
    res = auth.login("eric_s6", "Wave@9876", client_ip="1.2.3.4")
    assert res["user"]["username"] == "eric_s6"


def test_admin_user_creation_role_update_and_deactivation(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)

    teacher = auth.create_user_admin("prof_habimana", "Teach#2026", role="teacher", preferred_lang="en")
    assert teacher["role"] == "teacher"
    assert "password_hash" not in teacher

    login_res = auth.login("prof_habimana", "Teach#2026", client_ip="10.0.0.1")
    tok = login_res["access_token"]
    assert auth.authenticate(tok)["role"] == "teacher"

    # Promoting or changing role revokes prior token version
    promoted = auth.update_user_role(teacher["id"], role="admin")
    assert promoted["role"] == "admin"
    with pytest.raises(AuthError):
        auth.authenticate(tok)

    # Deactivating account blocks login and token auth
    new_tok = auth.login("prof_habimana", "Teach#2026", client_ip="10.0.0.1")["access_token"]
    deactivated = auth.update_user_role(teacher["id"], is_active=False)
    assert deactivated["is_active"] is False
    with pytest.raises(AuthError):
        auth.authenticate(new_tok)
    with pytest.raises(AuthError):
        auth.login("prof_habimana", "Teach#2026", client_ip="10.0.0.1")

    users = auth.list_users()
    assert len(users) == 1
    assert all("password_hash" not in u for u in users)


def test_database_schema_threads_and_postgres_lazy_adapter(tmp_path, monkeypatch):
    db = Database(tmp_path / "multi.db")
    db.init_schema()

    tables = {
        row["name"]
        for row in db.fetchall("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert {"users", "login_attempts", "teacher_messages", "teacher_notes", "audit_events"}.issubset(tables)

    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    student = auth.register_student("thread_u", "Phys!2026")

    errors: list[Exception] = []

    def worker(idx: int) -> None:
        try:
            msg_id = db.insert(
                "INSERT INTO teacher_messages (student_id, unite, question_sanitized, status) VALUES (?, ?, ?, ?)",
                (student["id"], 5, f"Question {idx}?", "pending"),
            )
            assert msg_id >= 1
            db.insert(
                "INSERT INTO audit_events (event_type, category, user_role, unite, latency_ms, details_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("ask", None, "student", 5, 12.5, "{}"),
            )
        except Exception as exc:  # pragma: no cover - surfaced via assertion below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len(db.fetchall("SELECT id FROM teacher_messages")) == 6

    # Lazy psycopg adapter test without real Postgres server
    recorded: list[tuple[str, tuple]] = []

    class _FakeCursor:
        def __init__(self):
            self.description = [("id",)]
            self.rowcount = 1
            self._last_sql = ""

        def execute(self, sql, params=()):
            self._last_sql = sql
            recorded.append((sql, tuple(params)))

        def fetchone(self):
            if "RETURNING id" in self._last_sql:
                return (42,)
            return None

        def fetchall(self):
            return []

        def close(self):
            pass

    class _FakeConn:
        def cursor(self):
            return _FakeCursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    fake_psycopg = types.ModuleType("psycopg")
    fake_psycopg.connect = lambda url: _FakeConn()
    monkeypatch.setitem(sys.modules, "psycopg", fake_psycopg)

    pg_db = Database(tmp_path / "unused.db", database_url="postgresql://user:pass@localhost/atelia")
    assert pg_db.is_postgres is True
    pg_db.init_schema()
    assert any("SERIAL PRIMARY KEY" in sql for sql, _ in recorded)

    new_id = pg_db.insert(
        "INSERT INTO audit_events (event_type, category, user_role, unite, latency_ms, details_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("test_q", "none?", "student", 5, 10.0, '{"note": "ok?"}'),
    )
    assert new_id == 42
    last_sql, last_params = recorded[-1]
    assert "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id" in last_sql
    assert last_params[1] == "none?"

    pg_db.fetchall(
        "SELECT id, username FROM users WHERE username LIKE '%demo%' AND role = ?",
        ("student",),
    )
    like_sql, like_params = recorded[-1]
    assert "LIKE '%%demo%%' AND role = %s" in like_sql
    assert like_params == ("student",)

    pg_db.fetchall("SELECT id FROM users WHERE username LIKE '%demo%'")
    like_no_param_sql, like_no_param_params = recorded[-1]
    assert "LIKE '%%demo%%'" in like_no_param_sql
    assert like_no_param_params == ()


def test_update_user_role_is_transactional_and_atomic_on_token_version(tmp_path, monkeypatch):
    db = Database(tmp_path / "atomic.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    user = auth.create_user_admin("atomic_teacher", "Teach#2026", role="teacher")

    tx_entered = {"count": 0}
    real_transaction = db.transaction

    def spy_transaction():
        tx_entered["count"] += 1
        return real_transaction()

    monkeypatch.setattr(db, "transaction", spy_transaction)

    # Simulate an interleaved logout incrementing token_version right after initial SELECT
    real_fetchone = db.fetchone
    injected = {"done": False}

    def interleaved_fetchone(sql, params=()):
        row = real_fetchone(sql, params)
        if not injected["done"] and "FROM users WHERE id = ?" in sql:
            injected["done"] = True
            db.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (user["id"],))
        return row

    monkeypatch.setattr(db, "fetchone", interleaved_fetchone)

    updated = auth.update_user_role(user["id"], role="admin")
    assert tx_entered["count"] >= 1
    assert updated["role"] == "admin"
    assert updated["token_version"] == 3


def test_login_and_verify_password_reject_overlong_password_without_scrypt(tmp_path, monkeypatch):
    db = Database(tmp_path / "dos.db")
    db.init_schema()
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    auth.register_student("longpw_u", "Phys#2026")
    stored = db.fetchone("SELECT password_hash FROM users WHERE username = ?", ("longpw_u",))["password_hash"]

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("hashlib.scrypt must not be called for passwords > 256 chars")

    monkeypatch.setattr(hashlib, "scrypt", fail_if_called)

    with pytest.raises(AuthError) as exc:
        auth.login("longpw_u", "A" * 257, client_ip="127.0.0.1")
    assert exc.value.status_code == 401

    with pytest.raises(AuthError) as unknown_exc:
        auth.login("unknown_user", "B" * 257, client_ip="127.0.0.1")
    assert unknown_exc.value.status_code == 401

    assert verify_password("A" * 257, stored) is False


def test_seed_demo_users_requires_env_and_is_idempotent(tmp_path, monkeypatch):
    from scripts import seed_demo_users

    db_file = tmp_path / "seed.db"
    monkeypatch.setattr("rag.config._load_dotenv", lambda: None)
    monkeypatch.setenv("DB_PATH", str(db_file))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("JWT_SECRET", SECRET)

    # Missing env vars -> fail loudly with exit code 1
    for var in ("DEMO_ADMIN_PASS", "DEMO_TEACHER_PASS", "DEMO_STUDENT_PASS"):
        monkeypatch.delenv(var, raising=False)
    assert seed_demo_users.main() == 1

    # Weak password -> fail loudly with exit code 1
    monkeypatch.setenv("DEMO_ADMIN_PASS", "weak")
    monkeypatch.setenv("DEMO_TEACHER_PASS", "Teach!2026")
    monkeypatch.setenv("DEMO_STUDENT_PASS", "Stud!2026")
    assert seed_demo_users.main() == 1

    # Valid strong env passwords -> seeds 3 accounts idempotently
    monkeypatch.setenv("DEMO_ADMIN_PASS", "Admin!2026")
    assert seed_demo_users.main() == 0
    assert seed_demo_users.main() == 0

    db = Database(db_file)
    auth = AuthService(db, jwt_secret=SECRET, expires_hours=12)
    users = {u["username"]: u for u in auth.list_users()}
    assert set(users.keys()) == {"admin_demo", "teacher_demo", "student_demo"}
    assert users["admin_demo"]["role"] == "admin"
    assert users["teacher_demo"]["role"] == "teacher"
    assert users["student_demo"]["role"] == "student"

    assert auth.login("admin_demo", "Admin!2026", client_ip="127.0.0.1")["user"]["role"] == "admin"
    assert auth.login("teacher_demo", "Teach!2026", client_ip="127.0.0.1")["user"]["role"] == "teacher"
    assert auth.login("student_demo", "Stud!2026", client_ip="127.0.0.1")["user"]["role"] == "student"

    # Re-seeding with a rotated env password updates the stored credentials cleanly
    monkeypatch.setenv("DEMO_STUDENT_PASS", "StudNew!2027")
    assert seed_demo_users.main([]) == 0
    assert auth.login("student_demo", "StudNew!2027", client_ip="127.0.0.1")["user"]["role"] == "student"
