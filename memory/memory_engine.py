from contextlib import contextmanager
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "database" / "nasa_memory.db"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class MemoryEngine:
    """NASA 3.0 persistent local memory."""

    def __init__(self, database_path=None):
        self.database_path = Path(database_path or DEFAULT_DB)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(
            str(self.database_path),
            timeout=10
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")

            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    verified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'created',
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session
                    ON messages(session_id);

                CREATE INDEX IF NOT EXISTS idx_tasks_status
                    ON tasks(status);

                CREATE INDEX IF NOT EXISTS idx_knowledge_topic
                    ON knowledge(topic);
            """)

    def create_session(self, title=""):
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO sessions(title, created_at) VALUES (?, ?)",
                (title, utc_now())
            )
            return cursor.lastrowid

    def add_message(self, session_id, role, content):
        if role not in ("system", "user", "assistant"):
            raise ValueError("Invalid message role")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message content cannot be empty")

        with self.connect() as db:
            cursor = db.execute(
                """INSERT INTO messages
                   (session_id, role, content, created_at)
                   VALUES (?, ?, ?, ?)""",
                (session_id, role, content, utc_now())
            )
            return cursor.lastrowid

    def get_messages(self, session_id, limit=100):
        limit = max(1, min(int(limit), 1000))

        with self.connect() as db:
            rows = db.execute(
                """SELECT id, session_id, role, content, created_at
                   FROM (
                       SELECT id, session_id, role, content, created_at
                       FROM messages
                       WHERE session_id = ?
                       ORDER BY id DESC
                       LIMIT ?
                   )
                   ORDER BY id ASC""",
                (session_id, limit)
            ).fetchall()

            return [dict(row) for row in rows]

    def search_messages(self, query, limit=50):
        limit = max(1, min(int(limit), 500))

        with self.connect() as db:
            rows = db.execute(
                """SELECT id, session_id, role, content, created_at
                   FROM messages
                   WHERE content LIKE ?
                   ORDER BY id DESC LIMIT ?""",
                ("%" + query + "%", limit)
            ).fetchall()

            return [dict(row) for row in rows]

    def create_task(self, title, description=""):
        if not title.strip():
            raise ValueError("Task title is required")

        now = utc_now()

        with self.connect() as db:
            cursor = db.execute(
                """INSERT INTO tasks
                   (title, description, status, created_at, updated_at)
                   VALUES (?, ?, 'pending', ?, ?)""",
                (title, description, now, now)
            )
            return cursor.lastrowid

    def update_task(self, task_id, status):
        allowed = ("pending", "in_progress", "completed", "blocked")

        if status not in allowed:
            raise ValueError("Invalid task status")

        with self.connect() as db:
            cursor = db.execute(
                """UPDATE tasks SET status = ?, updated_at = ?
                   WHERE id = ?""",
                (status, utc_now(), task_id)
            )
            return cursor.rowcount > 0

    def list_tasks(self, status=None):
        with self.connect() as db:
            if status:
                rows = db.execute(
                    "SELECT * FROM tasks WHERE status = ? ORDER BY id",
                    (status,)
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM tasks ORDER BY id"
                ).fetchall()

            return [dict(row) for row in rows]

    def add_knowledge(self, topic, content, source="", verified=False):
        if not topic.strip() or not content.strip():
            raise ValueError("Topic and content are required")

        with self.connect() as db:
            cursor = db.execute(
                """INSERT INTO knowledge
                   (topic, content, source, verified, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (topic, content, source, int(bool(verified)), utc_now())
            )
            return cursor.lastrowid

    def search_knowledge(self, query, verified_only=False, limit=50):
        limit = max(1, min(int(limit), 500))

        sql = """SELECT * FROM knowledge
                 WHERE (topic LIKE ? OR content LIKE ?)"""
        params = ["%" + query + "%", "%" + query + "%"]

        if verified_only:
            sql += " AND verified = 1"

        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        with self.connect() as db:
            rows = db.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def create_project(self, name, path="", summary=""):
        now = utc_now()

        with self.connect() as db:
            cursor = db.execute(
                """INSERT INTO projects
                   (name, path, status, summary, created_at, updated_at)
                   VALUES (?, ?, 'created', ?, ?, ?)""",
                (name, path, summary, now, now)
            )
            return cursor.lastrowid

    def list_projects(self):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM projects ORDER BY id"
            ).fetchall()
            return [dict(row) for row in rows]

    def stats(self):
        tables = ("sessions", "messages", "tasks", "knowledge", "projects")
        result = {}

        with self.connect() as db:
            for table in tables:
                result[table] = db.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]

        return result


if __name__ == "__main__":
    memory = MemoryEngine()
    print("NASA MEMORY ENGINE 1.0")
    print(json.dumps(memory.stats(), indent=2))
    print("DATABASE:", memory.database_path)