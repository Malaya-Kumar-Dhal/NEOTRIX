"""SQLite is the durable source of truth. Original evidence is never replaced."""
import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc(value: str) -> str:
    dt = datetime.fromisoformat(value)
    return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt).astimezone(UTC).isoformat()


def now() -> str:
    return datetime.now(UTC).isoformat()


class Store:
    def __init__(self, db_path: str | Path):
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._connection_lock = threading.Lock()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS raw_records (
          id TEXT PRIMARY KEY, source TEXT NOT NULL, content_hash TEXT NOT NULL,
          payload BLOB NOT NULL, ingested_at TEXT NOT NULL,
          UNIQUE(source, content_hash));
        CREATE TABLE IF NOT EXISTS documents (
          id TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL,
          text TEXT NOT NULL, published_at TEXT, observed_at TEXT NOT NULL,
          ingested_at TEXT NOT NULL, content_hash TEXT NOT NULL,
          metadata TEXT NOT NULL, UNIQUE(source, content_hash));
        CREATE INDEX IF NOT EXISTS ix_documents_time ON documents(observed_at);
        CREATE INDEX IF NOT EXISTS ix_documents_source ON documents(source);
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(id UNINDEXED, title, text);
        CREATE TABLE IF NOT EXISTS artifacts (
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
          created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_artifact_kind ON artifacts(kind, created_at);
        CREATE TABLE IF NOT EXISTS audit (
          id TEXT PRIMARY KEY, action TEXT NOT NULL, payload TEXT NOT NULL,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS watermarks (
          source TEXT PRIMARY KEY, cursor TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dead_letters (
          id TEXT PRIMARY KEY, source TEXT NOT NULL, error TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sources (
          id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
          interval_seconds INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
          progress TEXT NOT NULL, result TEXT, error TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        """)
        self.conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        connection = getattr(self._local, "connection", None)
        if connection is None:
            connection = sqlite3.connect(self._path, check_same_thread=False, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout=5000")
            self._local.connection = connection
            with self._connection_lock:
                self._connections.append(connection)
        return connection

    def add_raw(self, source: str, content_hash: str, payload: bytes) -> bool:
        cur = self.conn.execute("INSERT OR IGNORE INTO raw_records VALUES (?,?,?,?,?)",
                                (str(uuid.uuid4()), source, content_hash, payload, now()))
        self.conn.commit()
        return bool(cur.rowcount)

    def add_document(self, doc: dict[str, Any]) -> dict[str, Any]:
        value = dict(doc)
        value.setdefault("id", str(uuid.uuid4()))
        value.setdefault("title", value.get("source", "Untitled"))
        value.setdefault("published_at", None)
        value.setdefault("observed_at", now())
        value.setdefault("ingested_at", now())
        value.setdefault("metadata", {})
        value['observed_at'] = utc(value['observed_at'])
        value['ingested_at'] = utc(value['ingested_at'])
        if value['published_at']:
            value['published_at'] = utc(value['published_at'])
        cur = self.conn.execute("""INSERT OR IGNORE INTO documents
            (id,source,title,text,published_at,observed_at,ingested_at,content_hash,metadata)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            tuple(value[k] if k != "metadata" else json.dumps(value[k]) for k in
                  ("id", "source", "title", "text", "published_at", "observed_at", "ingested_at", "content_hash", "metadata")))
        if cur.rowcount:
            self.conn.execute("INSERT INTO documents_fts (id,title,text) VALUES (?,?,?)",
                              (value["id"], value["title"], value["text"]))
        self.conn.commit()
        value["inserted"] = bool(cur.rowcount)
        if not value['inserted']:
            row = self.conn.execute('SELECT * FROM documents WHERE source=? AND content_hash=?', (value['source'], value['content_hash'])).fetchone()
            value = {**dict(row), 'metadata': json.loads(row['metadata']), 'inserted': False}
        return value

    def list_documents(self, limit: int = 1000, as_of: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT d.* FROM documents d"
        params: list[Any] = []
        predicates = []
        if query:
            sql += " JOIN documents_fts ON d.id=documents_fts.id"
            predicates.append("documents_fts MATCH ?")
            params.append(query)
        if as_of:
            predicates.append("d.observed_at <= ? AND d.ingested_at <= ? AND (d.published_at IS NULL OR d.published_at <= ?)")
            params.extend([utc(as_of), utc(as_of), utc(as_of)])
        if predicates:
            sql += " WHERE " + " AND ".join(predicates)
        sql += " ORDER BY d.observed_at DESC LIMIT ?"
        params.append(max(1, min(limit, 10000)))
        rows = self.conn.execute(sql, params).fetchall()
        return [{**dict(row), "metadata": json.loads(row["metadata"])} for row in rows]

    def get_documents_by_ids(self, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        rows = self.conn.execute('SELECT * FROM documents WHERE id IN (' + ','.join('?' for _ in ids) + ')', ids).fetchall()
        return [{**dict(row), 'metadata': json.loads(row['metadata'])} for row in rows]

    def count_documents(self) -> int:
        return self.conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0]

    def add_artifact(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        value = {"id": str(uuid.uuid4()), "kind": kind, "payload": payload, "created_at": now()}
        self.conn.execute("INSERT INTO artifacts VALUES (?,?,?,?)",
                          (value["id"], kind, json.dumps(payload, default=str), value["created_at"]))
        self.conn.commit()
        return value

    def list_artifacts(self, kind: str, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM artifacts WHERE kind=? ORDER BY rowid DESC LIMIT ?",
                                 (kind, limit)).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def audit(self, action: str, payload: dict[str, Any]) -> None:
        self.conn.execute("INSERT INTO audit VALUES (?,?,?,?)",
                          (str(uuid.uuid4()), action, json.dumps(payload, default=str), now()))
        self.conn.commit()

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM audit ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def set_watermark(self, source: str, cursor: str) -> None:
        self.conn.execute("INSERT INTO watermarks VALUES (?,?,?) ON CONFLICT(source) DO UPDATE SET cursor=excluded.cursor,updated_at=excluded.updated_at",
                          (source, cursor, now()))
        self.conn.commit()

    def get_watermark(self, source: str) -> str | None:
        row = self.conn.execute("SELECT cursor FROM watermarks WHERE source=?", (source,)).fetchone()
        return row[0] if row else None

    def dead_letter(self, source: str, error: str, payload: str) -> None:
        self.conn.execute("INSERT INTO dead_letters VALUES (?,?,?,?,?)",
                          (str(uuid.uuid4()), source, error, payload[:20000], now()))
        self.conn.commit()

    def add_source(self, url: str, name: str, interval_seconds: int = 900) -> dict[str, Any]:
        self.conn.execute("INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?,?)",
                          (str(uuid.uuid4()), url, name, interval_seconds, 1, now()))
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM sources WHERE url=?", (url,)).fetchone()
        return dict(row)

    def list_sources(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.conn.execute("SELECT * FROM sources ORDER BY created_at")]

    def remove_source(self, source_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM sources WHERE id=?", (source_id,))
        self.conn.commit()
        return bool(cur.rowcount)

    def close(self) -> None:
        with self._connection_lock:
            for connection in self._connections:
                connection.close()
            self._connections.clear()

    def create_job(self, kind: str) -> dict:
        job_id, stamp = str(uuid.uuid4()), now()
        self.conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?)",
                          (job_id, kind, "queued", "queued", None, None, stamp, stamp))
        self.conn.commit()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return {**dict(row), "result": json.loads(row["result"]) if row["result"] else None} if row else None

    def list_jobs(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute("SELECT id FROM jobs ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [self.get_job(row["id"]) for row in rows]

    def update_job(self, job_id: str, *, status: str | None = None, progress: str | None = None,
                   result: dict | None = None, error: str | None = None) -> dict:
        current = self.get_job(job_id)
        if current is None:
            raise KeyError(job_id)
        self.conn.execute("""UPDATE jobs SET status=?,progress=?,result=?,error=?,updated_at=? WHERE id=?""",
                          (status or current["status"], progress or current["progress"],
                           json.dumps(result) if result is not None else
                           json.dumps(current["result"]) if current["result"] is not None else None,
                           error if error is not None else current["error"], now(), job_id))
        self.conn.commit()
        return self.get_job(job_id)
