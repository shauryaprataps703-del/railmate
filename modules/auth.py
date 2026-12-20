
import hashlib
import hmac
import secrets

import pymysql
from pymysql.cursors import DictCursor

from modules.database import get_connection


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()

    return f"{salt}${digest}"


def _verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False

    salt, expected = stored_hash.split("$", 1)

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()

    return hmac.compare_digest(actual, expected)


def register_user(full_name: str, email: str, password: str):
    full_name = full_name.strip()
    email_clean = email.strip().lower()

    if len(full_name) < 2:
        return False, "Enter your full name.", None

    if "@" not in email_clean or "." not in email_clean:
        return False, "Enter a valid email address.", None

    if len(password) < 6:
        return False, "Password must be at least 6 characters.", None

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(DictCursor)

        cursor.execute(
            "SELECT user_id FROM users WHERE email = %s",
            (email_clean,)
        )

        if cursor.fetchone():
            return False, "An account with this email already exists.", None

        pw_hash = _hash_password(password)

        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (full_name, email_clean, pw_hash)
        )

        conn.commit()
        user_id = cursor.lastrowid

        return True, "Account created! You are now signed in.", {
            "user_id": user_id,
            "full_name": full_name,
            "email": email_clean,
        }

    except pymysql.MySQLError as exc:
        if conn:
            conn.rollback()

        return False, f"Sign-up failed: {exc}", None

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def login_user(email: str, password: str):
    email_clean = email.strip().lower()

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(DictCursor)

        cursor.execute(
            """
            SELECT user_id, full_name, email, password_hash
            FROM users
            WHERE email = %s
            """,
            (email_clean,)
        )

        user = cursor.fetchone()

        if not user or not _verify_password(
            password, user["password_hash"]
        ):
            return False, "Invalid email or password.", None

        return True, f"Welcome back, {user['full_name']}!", {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
        }

    except pymysql.MySQLError as exc:
        return False, f"Login failed: {exc}", None

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
