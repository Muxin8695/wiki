from flask import Flask, render_template

from auth_utils import (
    current_user,
    ensure_master,
    get_registration_open,
    is_admin,
    is_author_or_above,
    is_editor,
)
from db import get_conn, init_db, insert_test_user, show_table
from views_admin import (
    admin_user_demote_view,
    admin_settings_save_view,
    admin_settings_view,
    admin_user_archive_view,
    admin_user_create_view,
    admin_user_delete_view,
    admin_user_restore_view,
    admin_user_promote_view,
    admin_users_view,
)
from views_auth import (
    dashboard_view,
    login_form_view,
    login_view,
    logout_view,
    register_form_view,
    register_view,
)
from views_pages import (
    page_create_view,
    page_delete_view,
    page_edit_view,
    page_lock_view,
    page_list_view,
    page_new_view,
    page_revisions_view,
    page_rollback_form_view,
    page_rollback_submit_view,
    page_save_view,
    page_unlock_view,
    page_view_view,
    revision_approve_view,
    revision_reject_view,
    revision_submit_view,
    revision_view_view,
)

app = Flask(__name__)
app.secret_key = "dev-secret"


@app.context_processor
def inject():
    return {
        "current_user": current_user,
        "is_admin": is_admin,
        "is_author_or_above": is_author_or_above,
        "is_editor": is_editor,
        "registration_open": get_registration_open(),
    }


@app.get("/")
def home():
    conn = get_conn()
    row = conn.execute("SELECT 1 AS ok").fetchone()
    conn.close()

    db_ok = row is not None and row["ok"] == 1
    return render_template("home.html", db_ok=db_ok)


@app.get("/login")
def login_form():
    return login_form_view()


@app.post("/login")
def login():
    return login_view()


@app.get("/logout")
def logout():
    return logout_view()


@app.get("/register")
def register_form():
    return register_form_view()


@app.post("/register")
def register():
    return register_view()


@app.get("/dashboard")
def dashboard():
    return dashboard_view()


@app.get("/admin/settings")
def admin_settings():
    return admin_settings_view()


@app.post("/admin/settings")
def admin_settings_save():
    return admin_settings_save_view()


@app.get("/admin/users")
def admin_users():
    return admin_users_view()


@app.post("/admin/users/create")
def admin_user_create():
    return admin_user_create_view()


@app.post("/admin/users/<int:user_id>/archive")
def admin_user_archive(user_id):
    return admin_user_archive_view(user_id)


@app.post("/admin/users/<int:user_id>/restore")
def admin_user_restore(user_id):
    return admin_user_restore_view(user_id)


@app.post("/admin/users/<int:user_id>/delete")
def admin_user_delete(user_id):
    return admin_user_delete_view(user_id)


@app.post("/admin/users/<int:user_id>/promote")
def admin_user_promote(user_id):
    return admin_user_promote_view(user_id)


@app.post("/admin/users/<int:user_id>/demote")
def admin_user_demote(user_id):
    return admin_user_demote_view(user_id)


@app.get("/pages")
def page_list():
    return page_list_view()


@app.get("/pages/new")
def page_new():
    return page_new_view()


@app.post("/pages/new")
def page_create():
    return page_create_view()


@app.get("/pages/<slug>/revisions")
def page_revisions(slug):
    return page_revisions_view(slug)


@app.get("/pages/<slug>/rollback")
def page_rollback_form(slug):
    return page_rollback_form_view(slug)


@app.post("/pages/<slug>/rollback")
def page_rollback_submit(slug):
    return page_rollback_submit_view(slug)


@app.post("/pages/<slug>/lock")
def page_lock(slug):
    return page_lock_view(slug)


@app.post("/pages/<slug>/unlock")
def page_unlock(slug):
    return page_unlock_view(slug)


@app.post("/pages/<slug>/delete")
def page_delete(slug):
    return page_delete_view(slug)


@app.get("/pages/<slug>")
def page_view(slug):
    return page_view_view(slug)


@app.get("/pages/<slug>/edit")
def page_edit(slug):
    return page_edit_view(slug)


@app.post("/pages/<slug>/edit")
def page_save(slug):
    return page_save_view(slug)


@app.post("/revisions/<int:revision_id>/submit")
def revision_submit(revision_id):
    return revision_submit_view(revision_id)


@app.get("/revisions/<int:revision_id>")
def revision_view(revision_id):
    return revision_view_view(revision_id)


@app.post("/revisions/<int:revision_id>/approve")
def revision_approve(revision_id):
    return revision_approve_view(revision_id)


@app.post("/revisions/<int:revision_id>/reject")
def revision_reject(revision_id):
    return revision_reject_view(revision_id)


if __name__ == "__main__":
    init_db()
    ensure_master()
    # insert_test_user()  # отключено: в вики допустимы только author/editor/admin
    # print(show_table())
    app.run(debug=True)
