"""User data access and credential verification helpers."""

from typing import Optional

from werkzeug.security import check_password_hash

from database.db import PathLike, get_connection


def get_user_by_id(user_id: int, db_path: Optional[PathLike] = None) -> Optional[dict]:
    """Fetch a user record (without password hash) by ID."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT user_id, username, role FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_username(
    username: str, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Fetch a full user record including password_hash by username."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT user_id, username, password_hash, role FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def verify_user_credentials(
    username: str, password: str, db_path: Optional[PathLike] = None
) -> Optional[dict]:
    """Return user dict (without password_hash) if credentials are valid, else None."""
    if not username or not password:
        return None
    user = get_user_by_username(username, db_path=db_path)
    if not user:
        return None
    if not check_password_hash(user["password_hash"], password):
        return None
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
    }
