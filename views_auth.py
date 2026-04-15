import sqlite3

from flask import redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from auth_utils import current_user, get_registration_open, is_editor, is_logged_in
from db import get_conn


def login_form_view():
    if is_logged_in():
        return redirect(url_for("home"))

    return render_template("login.html", error=None)


def login_view():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        return render_template("login.html", error="Введите логин и пароль."), 400

    conn = get_conn()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? AND archived_at IS NULL LIMIT 1",
        (username,),
    ).fetchone()

    if user is None:
        conn.close()
        return render_template("login.html", error="Пользователь не найден."), 404

    valid_password = check_password_hash(user["password"], password)
    if not valid_password and user["password"] == password:
        conn.execute(
            "UPDATE users SET password = ? WHERE id = ?",
            (generate_password_hash(password), user["id"]),
        )
        conn.commit()
        valid_password = True
    conn.close()

    if not valid_password:
        return render_template("login.html", error="Неверный пароль."), 401

    session.clear()
    session["user_id"] = user["id"]
    session["role"] = user["role"]

    next_url = request.form.get("next", "").strip()
    if next_url:
        return redirect(next_url)
    return redirect(url_for("dashboard"))


def logout_view():
    session.clear()
    return redirect(url_for("home"))


def register_form_view():
    if session.get("user_id") is not None:
        return redirect(url_for("dashboard"))
    if not get_registration_open():
        return render_template("register.html", registration_disabled=True, error=None), 403
    return render_template("register.html", registration_disabled=False, error=None)


def register_view():
    if not get_registration_open():
        return render_template("register.html", registration_disabled=True, error=None), 403

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""

    if not username or not password:
        return render_template(
            "register.html",
            registration_disabled=False,
            error="Введите логин и пароль.",
        ), 400

    if len(username) < 2:
        return render_template(
            "register.html",
            registration_disabled=False,
            error="Логин слишком короткий.",
        ), 400

    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, 'author')",
            (username, generate_password_hash(password)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return render_template(
            "register.html",
            registration_disabled=False,
            error="Этот логин уже занят.",
        ), 409

    conn.close()
    return redirect(url_for("login_form"))


def dashboard_view():
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))

    user = current_user()
    if user is None:
        session.clear()
        return redirect(url_for("login_form"))

    conn = get_conn()
    rows = conn.execute(
        """
        SELECT r.id AS revision_id, r.page_id, r.content, r.created_at, p.slug, p.title
        FROM revisions r
        JOIN pages p ON r.page_id = p.id
        WHERE r.author_id = ? AND r.status = 'draft'
        ORDER BY r.created_at DESC
        """,
        (user["id"],),
    ).fetchall()
    draft_revisions = [dict(row) for row in rows]

    pending_queue = []
    if is_editor():
        pending_queue = [
            dict(row)
            for row in conn.execute(
                """
                SELECT r.id AS revision_id, r.page_id, r.created_at, p.slug, p.title, u.username AS author_username
                FROM revisions r
                JOIN pages p ON r.page_id = p.id
                LEFT JOIN users u ON r.author_id = u.id
                WHERE r.status = 'pending'
                ORDER BY r.created_at ASC
                """
            ).fetchall()
        ]

    my_pending = [
        dict(row)
        for row in conn.execute(
            """
            SELECT r.id AS revision_id, r.page_id, r.created_at, p.slug, p.title
            FROM revisions r
            JOIN pages p ON r.page_id = p.id
            WHERE r.author_id = ? AND r.status = 'pending'
            ORDER BY r.created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    ]
    conn.close()

    return render_template(
        "dashboard.html",
        user=user,
        draft_revisions=draft_revisions,
        pending_queue=pending_queue,
        my_pending=my_pending,
    )
