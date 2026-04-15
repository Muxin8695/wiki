import re

from flask import abort, flash, redirect, render_template, request, url_for

from auth_utils import current_user, is_admin, is_author_or_above, is_editor, is_logged_in
from db import get_conn


def slugify(title: str) -> str:
    """Преобразовать заголовок в slug для URL."""
    slug = title.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[-\s]+", "-", slug)
    return slug or "page"


def ensure_unique_slug(conn, slug: str, exclude_page_id=None) -> str:
    """Гарантировать уникальность slug. Если занят — добавляет -1, -2, ..."""
    base = slug
    n = 0
    while True:
        candidate = f"{base}-{n}" if n else base
        row = conn.execute(
            "SELECT id FROM pages WHERE slug = ?",
            (candidate,),
        ).fetchone()
        if row is None or (exclude_page_id is not None and row["id"] == exclude_page_id):
            return candidate
        n += 1


def get_latest_approved_revision(conn, page_id: int):
    """Вернуть последнюю ревизию страницы со статусом approved или None."""
    return conn.execute(
        """
        SELECT id, page_id, author_id, content, status, reviewer_id, review_note, rollback_reason, created_at
        FROM revisions
        WHERE page_id = ? AND status = 'approved'
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (page_id,),
    ).fetchone()


def get_latest_revision(conn, page_id: int):
    """Вернуть последнюю по времени ревизию страницы (любой статус) или None."""
    return conn.execute(
        """
        SELECT id, page_id, author_id, content, status, created_at
        FROM revisions
        WHERE page_id = ?
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (page_id,),
    ).fetchone()


def get_edit_content(conn, page_id: int, user: dict) -> str:
    """Контент для формы редактирования: approved или последняя видимая ревизия."""
    rev_approved = get_latest_approved_revision(conn, page_id)
    if rev_approved is not None:
        return rev_approved["content"] or ""

    rev_latest = get_latest_revision(conn, page_id)
    if rev_latest is None:
        return ""

    if rev_latest["author_id"] == user["id"] or user["role"] in ("editor", "admin"):
        return rev_latest["content"] or ""
    return ""


def get_page_by_slug(slug: str):
    """Найти страницу по slug; контент и дата ревизии — из последней утверждённой ревизии."""
    conn = get_conn()
    page = conn.execute(
        """
        SELECT
            p.id,
            p.title,
            p.slug,
            p.author_id,
            p.is_locked,
            p.created_at,
            u.username AS author_username
        FROM pages p
        LEFT JOIN users u ON p.author_id = u.id
        WHERE p.slug = ?
        """,
        (slug,),
    ).fetchone()
    if page is None:
        conn.close()
        return None

    page = dict(page)
    rev = get_latest_approved_revision(conn, page["id"])
    conn.close()

    if rev is not None:
        page["content"] = rev["content"]
        page["revision_created_at"] = rev["created_at"]
    else:
        page["content"] = None
        page["revision_created_at"] = None

    return page


def page_list_view():
    conn = get_conn()
    pages = conn.execute(
        """
        SELECT DISTINCT p.id, p.title, p.slug, p.created_at
        FROM pages p
        INNER JOIN revisions r ON r.page_id = p.id AND r.status = 'approved'
        ORDER BY p.title
        """
    ).fetchall()
    conn.close()
    return render_template("page_list.html", pages=pages)


def page_new_view():
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)
    return render_template("page_new.html", error=None)


def page_create_view():
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    title = (request.form.get("title") or "").strip()
    content = request.form.get("content") or ""

    if not title:
        return render_template("page_new.html", error="Введите заголовок страницы.")

    conn = get_conn()
    existing = conn.execute(
        "SELECT id FROM pages WHERE title = ?",
        (title,),
    ).fetchone()
    if existing is not None:
        conn.close()
        return render_template(
            "page_new.html",
            error="Страница с таким заголовком уже существует.",
        )

    slug = slugify(title)
    slug = ensure_unique_slug(conn, slug)
    user = current_user()

    cursor = conn.execute(
        "INSERT INTO pages (title, slug, author_id) VALUES (?, ?, ?)",
        (title, slug, user["id"]),
    )
    page_id = cursor.lastrowid

    if user["role"] in ("editor", "admin"):
        status = "approved"
    else:
        status = "draft"

    conn.execute(
        """INSERT INTO revisions (page_id, author_id, content, status) VALUES (?, ?, ?, ?)""",
        (page_id, user["id"], content, status),
    )
    conn.commit()
    conn.close()

    flash("Страница создана.")
    return redirect(url_for("page_view", slug=slug))


def page_view_view(slug: str):
    page = get_page_by_slug(slug)
    if page is None:
        abort(404)
    can_edit = False
    if is_author_or_above():
        can_edit = not page.get("is_locked") or is_editor()

    return render_template("page_view.html", page=page, can_edit=can_edit)


def page_lock_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_admin():
        abort(403)

    conn = get_conn()
    page = conn.execute("SELECT id, slug FROM pages WHERE slug = ?", (slug,)).fetchone()
    if page is None:
        conn.close()
        abort(404)
    conn.execute("UPDATE pages SET is_locked = 1 WHERE id = ?", (page["id"],))
    conn.commit()
    conn.close()
    flash("Страница заблокирована.")
    return redirect(url_for("page_view", slug=slug))


def page_unlock_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_admin():
        abort(403)

    conn = get_conn()
    page = conn.execute("SELECT id, slug FROM pages WHERE slug = ?", (slug,)).fetchone()
    if page is None:
        conn.close()
        abort(404)
    conn.execute("UPDATE pages SET is_locked = 0 WHERE id = ?", (page["id"],))
    conn.commit()
    conn.close()
    flash("Страница разблокирована.")
    return redirect(url_for("page_view", slug=slug))


def page_delete_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_admin():
        abort(403)

    conn = get_conn()
    page = conn.execute("SELECT id, slug FROM pages WHERE slug = ?", (slug,)).fetchone()
    if page is None:
        conn.close()
        abort(404)
    conn.execute("DELETE FROM revisions WHERE page_id = ?", (page["id"],))
    conn.execute("DELETE FROM pages WHERE id = ?", (page["id"],))
    conn.commit()
    conn.close()
    flash("Страница удалена.")
    return redirect(url_for("page_list"))


def page_revisions_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    conn = get_conn()
    page = conn.execute(
        "SELECT id, title, slug FROM pages WHERE slug = ?",
        (slug,),
    ).fetchone()
    if page is None:
        conn.close()
        abort(404)
    page = dict(page)

    if is_editor():
        rows = conn.execute(
            """
            SELECT r.id, r.status, r.created_at, r.review_note, r.rollback_reason,
                   u1.username AS author_username, u2.username AS reviewer_username
            FROM revisions r
            LEFT JOIN users u1 ON r.author_id = u1.id
            LEFT JOIN users u2 ON r.reviewer_id = u2.id
            WHERE r.page_id = ?
            ORDER BY r.created_at DESC
            """,
            (page["id"],),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT r.id, r.status, r.created_at, r.review_note, r.rollback_reason,
                   u1.username AS author_username, u2.username AS reviewer_username
            FROM revisions r
            LEFT JOIN users u1 ON r.author_id = u1.id
            LEFT JOIN users u2 ON r.reviewer_id = u2.id
            WHERE r.page_id = ? AND r.status = 'approved'
            ORDER BY r.created_at DESC
            """,
            (page["id"],),
        ).fetchall()

    revisions = [dict(row) for row in rows]
    conn.close()
    return render_template(
        "page_revisions.html",
        page=page,
        revisions=revisions,
    )


def page_edit_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    page = get_page_by_slug(slug)
    if page is None:
        abort(404)

    if page["is_locked"] and not is_editor():
        flash("Страница заблокирована. Редактировать могут только редактор и мастер.")
        return redirect(url_for("page_view", slug=slug))

    conn = get_conn()
    content = get_edit_content(conn, page["id"], current_user())
    conn.close()

    return render_template("page_edit.html", page=page, content=content, error=None)


def page_save_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    page = get_page_by_slug(slug)
    if page is None:
        abort(404)

    if page["is_locked"] and not is_editor():
        flash("Страница заблокирована.")
        return redirect(url_for("page_view", slug=slug))

    content = request.form.get("content") or ""
    user = current_user()

    conn = get_conn()
    if user["role"] in ("editor", "admin"):
        status = "approved"
    else:
        status = "pending"

    conn.execute(
        """INSERT INTO revisions (page_id, author_id, content, status) VALUES (?, ?, ?, ?)""",
        (page["id"], user["id"], content, status),
    )
    conn.commit()
    conn.close()

    if status == "approved":
        flash("Изменения сохранены.")
    else:
        flash("Изменения отправлены на проверку.")
    return redirect(url_for("page_view", slug=slug))


def revision_submit_view(revision_id: int):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    conn = get_conn()
    rev = conn.execute(
        "SELECT id, page_id, author_id, status FROM revisions WHERE id = ?",
        (revision_id,),
    ).fetchone()
    if rev is None or rev["status"] != "draft":
        conn.close()
        abort(404)

    user = current_user()
    if rev["author_id"] != user["id"] and not is_editor():
        conn.close()
        abort(403)

    conn.execute("UPDATE revisions SET status = 'pending' WHERE id = ?", (revision_id,))
    conn.commit()
    page = conn.execute("SELECT slug FROM pages WHERE id = ?", (rev["page_id"],)).fetchone()
    conn.close()

    flash("Черновик отправлен на проверку.")
    if page:
        return redirect(url_for("page_view", slug=page["slug"]))
    return redirect(url_for("dashboard"))


def revision_view_view(revision_id: int):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_author_or_above():
        abort(403)

    conn = get_conn()
    rev = conn.execute(
        """
        SELECT r.id, r.page_id, r.author_id, r.content, r.status, r.reviewer_id, r.review_note, r.created_at,
               p.title AS page_title, p.slug AS page_slug
        FROM revisions r
        JOIN pages p ON r.page_id = p.id
        WHERE r.id = ?
        """,
        (revision_id,),
    ).fetchone()
    if rev is None:
        conn.close()
        abort(404)

    rev = dict(rev)
    author = (
        conn.execute("SELECT username FROM users WHERE id = ?", (rev["author_id"],)).fetchone()
        if rev.get("author_id")
        else None
    )
    rev["author_username"] = author["username"] if author else "—"
    conn.close()

    user = current_user()
    if is_editor():
        can_view = True
    else:
        can_view = (rev["author_id"] == user["id"]) or (rev["status"] == "approved")
    if not can_view:
        abort(403)

    can_approve_reject = is_editor() and rev["status"] == "pending"
    return render_template(
        "revision_view.html",
        revision=rev,
        can_approve_reject=can_approve_reject,
    )


def revision_approve_view(revision_id: int):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_editor():
        abort(403)

    conn = get_conn()
    rev = conn.execute(
        "SELECT id, page_id, author_id, status FROM revisions WHERE id = ?",
        (revision_id,),
    ).fetchone()
    if rev is None or rev["status"] != "pending":
        conn.close()
        abort(404)

    user = current_user()
    conn.execute(
        "UPDATE revisions SET status = 'approved', reviewer_id = ? WHERE id = ?",
        (user["id"], revision_id),
    )
    conn.commit()
    page = conn.execute("SELECT slug FROM pages WHERE id = ?", (rev["page_id"],)).fetchone()
    conn.close()

    flash("Ревизия утверждена.")
    if page:
        return redirect(url_for("page_view", slug=page["slug"]))
    return redirect(url_for("dashboard"))


def revision_reject_view(revision_id: int):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_editor():
        abort(403)

    conn = get_conn()
    rev = conn.execute(
        "SELECT id, page_id, author_id, status FROM revisions WHERE id = ?",
        (revision_id,),
    ).fetchone()
    if rev is None or rev["status"] != "pending":
        conn.close()
        abort(404)

    user = current_user()
    review_note = (request.form.get("review_note") or "").strip()

    conn.execute(
        "UPDATE revisions SET status = 'rejected', reviewer_id = ?, review_note = ? WHERE id = ?",
        (user["id"], review_note or None, revision_id),
    )
    conn.commit()
    page = conn.execute("SELECT slug FROM pages WHERE id = ?", (rev["page_id"],)).fetchone()
    conn.close()

    flash("Ревизия отклонена.")
    if page:
        return redirect(url_for("page_view", slug=page["slug"]))
    return redirect(url_for("dashboard"))


def page_rollback_form_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_editor():
        abort(403)

    conn = get_conn()
    page = conn.execute(
        "SELECT id, title, slug FROM pages WHERE slug = ?",
        (slug,),
    ).fetchone()
    if page is None:
        conn.close()
        abort(404)
    page = dict(page)

    rows = conn.execute(
        """
        SELECT r.id, r.created_at, u.username AS author_username
        FROM revisions r
        LEFT JOIN users u ON r.author_id = u.id
        WHERE r.page_id = ? AND r.status = 'approved'
        ORDER BY r.created_at DESC
        """,
        (page["id"],),
    ).fetchall()
    approved_revisions = [dict(row) for row in rows]
    conn.close()

    return render_template(
        "page_rollback.html",
        page=page,
        approved_revisions=approved_revisions,
    )


def page_rollback_submit_view(slug: str):
    if not is_logged_in():
        return redirect(url_for("login_form", next=request.url))
    if not is_editor():
        abort(403)

    conn = get_conn()
    page = conn.execute(
        "SELECT id, title, slug FROM pages WHERE slug = ?",
        (slug,),
    ).fetchone()
    if page is None:
        conn.close()
        abort(404)

    revision_id = request.form.get("revision_id")
    if not revision_id:
        conn.close()
        abort(400)
    try:
        revision_id = int(revision_id)
    except ValueError:
        conn.close()
        abort(400)

    rev = conn.execute(
        "SELECT id, page_id, content, status FROM revisions WHERE id = ? AND page_id = ?",
        (revision_id, page["id"]),
    ).fetchone()
    if rev is None or rev["status"] != "approved":
        conn.close()
        abort(404)

    user = current_user()
    rollback_reason = (request.form.get("rollback_reason") or "").strip() or None

    conn.execute(
        """
        INSERT INTO revisions (page_id, author_id, content, status, rollback_reason)
        VALUES (?, ?, ?, 'approved', ?)
        """,
        (page["id"], user["id"], rev["content"], rollback_reason),
    )
    conn.commit()
    conn.close()

    flash("Откат выполнен.")
    return redirect(url_for("page_view", slug=slug))
