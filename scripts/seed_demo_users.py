"""Seed demo accounts (admin_demo, teacher_demo, student_demo) strictly from environment variables.

Usage:
    Set DEMO_ADMIN_PASS, DEMO_TEACHER_PASS, and DEMO_STUDENT_PASS (each >= 8 chars with letter, digit, symbol),
    then run:
        python scripts/seed_demo_users.py
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.auth import AuthService, hash_password, validate_password_strength  # noqa: E402
from rag.config import get_settings  # noqa: E402
from rag.db import Database  # noqa: E402

DEMO_ACCOUNTS = (
    ("admin_demo", "DEMO_ADMIN_PASS", "admin", "en"),
    ("teacher_demo", "DEMO_TEACHER_PASS", "teacher", "en"),
    ("student_demo", "DEMO_STUDENT_PASS", "student", "rw"),
)


def build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(
        description=(
            "Seed admin_demo, teacher_demo, and student_demo accounts idempotently "
            "using DEMO_ADMIN_PASS, DEMO_TEACHER_PASS, and DEMO_STUDENT_PASS environment variables."
        )
    )


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args([] if argv is None else argv)
    settings = get_settings()

    missing: list[str] = []
    passwords: dict[str, str] = {}
    for _, env_var, _, _ in DEMO_ACCOUNTS:
        value = os.getenv(env_var, "").strip()
        if not value:
            missing.append(env_var)
        else:
            passwords[env_var] = value

    if missing:
        print(
            "Error: missing required environment variable(s): "
            + ", ".join(missing)
            + ". Set strong passwords (>=8 chars, letter + digit + symbol) before running seed_demo_users.py.",
            file=sys.stderr,
        )
        return 1

    for _, env_var, _, _ in DEMO_ACCOUNTS:
        pw_err = validate_password_strength(passwords[env_var])
        if pw_err is not None:
            print(f"Error: {env_var} is too weak: {pw_err}", file=sys.stderr)
            return 1

    db = Database(settings.db_path, settings.database_url)
    db.init_schema()
    auth = AuthService(db, settings.jwt_secret, settings.jwt_expires_hours)

    try:
        seeded: list[str] = []
        for username, env_var, role, lang in DEMO_ACCOUNTS:
            pw = passwords[env_var]
            existing = db.fetchone(
                "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                (username,),
            )
            if existing is None:
                auth.create_user_admin(username=username, password=pw, role=role, preferred_lang=lang)
                seeded.append(f"{username} ({role}, created)")
            else:
                db.execute(
                    "UPDATE users SET password_hash = ?, role = ?, preferred_lang = ?, is_active = 1, "
                    "token_version = token_version + 1 WHERE id = ?",
                    (hash_password(pw), role, lang, int(existing["id"])),
                )
                seeded.append(f"{username} ({role}, updated)")
    finally:
        db.close()

    print("Seeded demo accounts: " + ", ".join(seeded))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
