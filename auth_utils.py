from flask import session
from werkzeug.security import generate_password_hash

from db import get_conn


def create_user(username, password, role):
    """Создать пользователя с указанным логином, паролем и ролью."""
    password_hash = generate_password_hash(password)

    conn = get_conn()
    conn.execute(
        "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
        (username, password_hash, role),
    )
    conn.commit()
    conn.close()


def ensure_master():
    """Убедиться, что в системе есть хотя бы один администратор."""
    conn = get_conn()
    row = conn.execute(
        "SELECT id FROM users WHERE role = 'admin' AND archived_at IS NULL LIMIT 1"
    ).fetchone()
    conn.close()

    if row is None:
        create_user("master", "master", "admin")


def get_registration_open():
    conn = get_conn()
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'registration_open'"
    ).fetchone()
    conn.close()
    return row is not None and row["value"] == "1"


def is_logged_in():
    return session.get("user_id") is not None


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None

    conn = get_conn()
    user = conn.execute(
        "SELECT * FROM users WHERE id = ? AND archived_at IS NULL",
        (user_id,),
    ).fetchone()
    conn.close()
    return user


def is_admin():
    user = current_user()
    return user is not None and user["role"] == "admin"


def is_author_or_above():
    """Может ли текущий пользователь создавать и править страницы."""
    user = current_user()
    return user is not None and user["role"] in ("author", "editor", "admin")


def is_editor():
    """Может ли текущий пользователь править заблокированные страницы и модерировать."""
    user = current_user()
    return user is not None and user["role"] in ("editor", "admin")
