import sqlite3

DB_PATH = "database.db"


def get_conn():
    """Вернуть соединение с SQLite. Вызывающий обязан закрыть соединение."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _migrate_content_to_revisions(conn):
    """
    Один раз: для каждой страницы с контентом создать одну ревизию со статусом approved,
    затем удалить столбец content из pages (через пересоздание таблицы).
    """
    cursor = conn.execute("PRAGMA table_info(pages)")
    columns = [row[1] for row in cursor.fetchall()]
    if "content" not in columns:
        return

    conn.execute(
        """
        INSERT INTO revisions (page_id, author_id, content, status, created_at)
        SELECT id, author_id, content, 'approved', created_at
        FROM pages
        """
    )

    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        """
        CREATE TABLE pages_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE,
            slug TEXT NOT NULL UNIQUE,
            author_id INTEGER,
            is_locked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            FOREIGN KEY (author_id) REFERENCES users(id)
        )
        """
    )
    conn.execute(
        """
        INSERT INTO pages_new (id, title, slug, author_id, is_locked, created_at)
        SELECT id, title, slug, author_id, is_locked, created_at FROM pages
        """
    )
    conn.execute("DROP TABLE pages")
    conn.execute("ALTER TABLE pages_new RENAME TO pages")
    conn.execute("PRAGMA foreign_keys = ON")


def init_db():
    """Создать служебные таблицы, если их еще нет."""
    conn = get_conn()

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('registration_open', '0')"
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('author', 'editor', 'admin')),
            archived_at TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE,
            slug TEXT NOT NULL UNIQUE,
            author_id INTEGER,
            is_locked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            FOREIGN KEY (author_id) REFERENCES users(id)
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            page_id INTEGER NOT NULL,
            author_id INTEGER,
            content TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL CHECK (status IN ('draft', 'pending', 'approved', 'rejected')),
            reviewer_id INTEGER,
            review_note TEXT,
            rollback_reason TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
            FOREIGN KEY (page_id) REFERENCES pages(id),
            FOREIGN KEY (author_id) REFERENCES users(id),
            FOREIGN KEY (reviewer_id) REFERENCES users(id)
        )
        """
    )

    _migrate_content_to_revisions(conn)

    conn.commit()
    conn.close()


def insert_test_user():
    """Добавить одного тестового пользователя (для проверки таблицы)."""
    conn = get_conn()
    row = conn.execute(
        "SELECT id FROM users WHERE username = ? LIMIT 1",
        ("testuser",),
    ).fetchone()
    conn.close()

    if row is None:
        from auth_utils import create_user

        create_user("testuser", "testpass", "author")


def show_table():
    """Вернуть содержимое таблицы users как список словарей."""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]
