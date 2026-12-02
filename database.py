import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")


def get_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_database():
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_repositories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id INTEGER UNIQUE,
            full_name TEXT NOT NULL,
            description TEXT NOT NULL,
            language TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0,
            html_url TEXT,
            notes TEXT DEFAULT '',
            saved_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def get_repositories(search_query: str = "", language_filter: str = "", sort_by: str = "newest"):
    """
    Отримує збережені репозиторії з виконанням пошуку, фільтрації
    та сортування безпосередньо засобами SQL.
    """
    conn = get_connection()
    sql = "SELECT * FROM saved_repositories WHERE 1=1"
    params = []

    if search_query:
        sql += " AND (full_name LIKE ? OR description LIKE ? OR notes LIKE ?)"
        pattern = f"%{search_query}%"
        params.extend([pattern, pattern, pattern])

    if language_filter:
        sql += " AND language = ?"
        params.append(language_filter)

    if sort_by == "stars_desc":
        sql += " ORDER BY stars DESC, id DESC"
    elif sort_by == "name_asc":
        sql += " ORDER BY full_name ASC"
    else:
        sql += " ORDER BY id DESC"

    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def get_distinct_languages():
    """Повертає список унікальних мов програмування серед збережених записів."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT DISTINCT language FROM saved_repositories ORDER BY language ASC"
    ).fetchall()
    conn.close()
    return [row["language"] for row in rows]


def get_statistics() -> dict:
    """Індивідуальна функція: розрахунок статистики за локальною базою даних."""
    conn = get_connection()
    summary = conn.execute("""
        SELECT
            COUNT(*) AS total_count,
            COALESCE(SUM(stars), 0) AS total_stars,
            COALESCE(MAX(stars), 0) AS max_stars
        FROM saved_repositories
    """).fetchone()

    top_lang = conn.execute("""
        SELECT language, COUNT(*) AS cnt
        FROM saved_repositories
        GROUP BY language
        ORDER BY cnt DESC
        LIMIT 1
    """).fetchone()
    conn.close()

    return {
        "total_count": summary["total_count"],
        "total_stars": summary["total_stars"],
        "max_stars": summary["max_stars"],
        "top_language": top_lang["language"] if top_lang else "—"
    }


def get_repository_by_id(repo_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM saved_repositories WHERE id = ?", (repo_id,)).fetchone()
    conn.close()
    return row


def get_repository_by_external_id(external_id: int):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM saved_repositories WHERE external_id = ?",
        (external_id,)
    ).fetchone()
    conn.close()
    return row


def add_repository(
    full_name: str,
    description: str,
    language: str,
    stars: int,
    html_url: str = "",
    notes: str = "",
    external_id=None
) -> int:
    conn = get_connection()
    cursor = conn.execute("""
        INSERT INTO saved_repositories (external_id, full_name, description, language, stars, html_url, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (external_id, full_name, description, language, stars, html_url, notes))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return new_id


def update_repository(repo_id: int, description: str, language: str, notes: str):
    conn = get_connection()
    conn.execute("""
        UPDATE saved_repositories
        SET description = ?, language = ?, notes = ?
        WHERE id = ?
    """, (description, language, notes, repo_id))
    conn.commit()
    conn.close()


def delete_repository(repo_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM saved_repositories WHERE id = ?", (repo_id,))
    conn.commit()
    conn.close()