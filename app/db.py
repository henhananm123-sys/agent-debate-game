"""Storage. In Docker Compose: the PostgreSQL server "db". Alone (make run) and in tests: one SQLite file."""
import json
import os
import sqlite3
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS debates (
    id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    persona TEXT NOT NULL,
    status TEXT NOT NULL,            -- active | done | safety
    total INTEGER,
    verdict_json TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    debate_id TEXT NOT NULL REFERENCES debates(id),
    role TEXT NOT NULL,              -- agent | user
    round INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_debate ON messages(debate_id);
CREATE INDEX IF NOT EXISTS idx_debates_total ON debates(total);
"""


class DatabaseError(RuntimeError):
    """The database did not answer. Routes turn this into HTTP 500 with a clear message."""


def open_database(address: str):
    """`address` is a postgresql:// address or the path of a SQLite file."""
    return PostgresDatabase(address) if address.startswith("postgresql://") else Database(address)


class Database:
    def __init__(self, path: str):
        self.path = path
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def _run(self, sql, args=()):
        c = self._conn()
        try:
            with c:
                return [dict(r) for r in c.execute(sql, args).fetchall()]
        finally:
            c.close()

    def create_debate(self, decision: str, persona: str, status: str = "active") -> str:
        debate_id = uuid.uuid4().hex
        self._run(
            "INSERT INTO debates (id, decision, persona, status, created_at) VALUES (?,?,?,?,?)",
            (debate_id, decision, persona, status, time.time()),
        )
        return debate_id

    def get_debate(self, debate_id: str) -> dict | None:
        rows = self._run("SELECT * FROM debates WHERE id=?", (debate_id,))
        if not rows:
            return None
        debate = rows[0]
        raw = debate.pop("verdict_json")
        debate["verdict"] = json.loads(raw) if raw else None
        debate["messages"] = self._run(
            "SELECT role, round, content FROM messages WHERE debate_id=? ORDER BY id", (debate_id,)
        )
        return debate

    def add_message(self, debate_id: str, role: str, round_no: int, content: str):
        self._run(
            "INSERT INTO messages (debate_id, role, round, content, created_at) VALUES (?,?,?,?,?)",
            (debate_id, role, round_no, content, time.time()),
        )

    def set_status(self, debate_id: str, status: str):
        self._run("UPDATE debates SET status=? WHERE id=?", (status, debate_id))

    def save_verdict(self, debate_id: str, verdict: dict):
        self._run(
            "UPDATE debates SET status='done', total=?, verdict_json=? WHERE id=?",
            (verdict["total"], json.dumps(verdict), debate_id),
        )

    _LIST = "SELECT id, decision, persona, total, created_at FROM debates WHERE status='done' "

    def history(self, limit: int = 50) -> list[dict]:
        return self._run(self._LIST + "ORDER BY created_at DESC LIMIT ?", (limit,))

    def leaderboard(self, limit: int = 10) -> list[dict]:
        return self._run(self._LIST + "ORDER BY total DESC, created_at ASC LIMIT ?", (limit,))

    def close(self):
        pass  # SQLite opens and closes the file for every call


class PostgresDatabase(Database):
    """The same calls on PostgreSQL. The password comes from the variable PGPASSWORD."""

    def __init__(self, address: str):
        from psycopg.rows import dict_row  # imported here: SQLite users do not need it
        from psycopg_pool import ConnectionPool

        # check: a connection that died (for example after a database restart) is replaced before use
        self._pool = ConnectionPool(
            address, min_size=1, max_size=5, timeout=10, check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row}, open=False,
        )
        self._pool.open(wait=True, timeout=60)
        schema = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY")
        self._run(schema.replace(" REAL ", " DOUBLE PRECISION "))

    def _run(self, sql, args=()):
        import psycopg
        from psycopg_pool import PoolTimeout

        # PostgreSQL writes %s where SQLite writes ?, and cannot store the character NUL
        args = tuple(a.replace("\x00", "") if isinstance(a, str) else a for a in args)
        try:
            with self._pool.connection() as c:
                cursor = c.execute(sql.replace("?", "%s"), args or None)
                return cursor.fetchall() if cursor.description else []
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise DatabaseError(str(exc)) from exc

    def close(self):
        self._pool.close()
