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
        CREATE TABLE IF NOT EXISTS datasets (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL,
          record_count INTEGER NOT NULL DEFAULT 0, size_bytes INTEGER NOT NULL DEFAULT 0,
          content_hash TEXT,
          ingested_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS raw_records (
          id TEXT PRIMARY KEY, dataset_id TEXT, source TEXT NOT NULL, content_hash TEXT NOT NULL,
          payload BLOB NOT NULL, ingested_at TEXT NOT NULL,
          UNIQUE(source, content_hash));
        CREATE TABLE IF NOT EXISTS documents (
          id TEXT PRIMARY KEY, dataset_id TEXT, source TEXT NOT NULL, title TEXT NOT NULL,
          text TEXT NOT NULL, published_at TEXT, observed_at TEXT NOT NULL,
          ingested_at TEXT NOT NULL, content_hash TEXT NOT NULL,
          metadata TEXT NOT NULL, UNIQUE(source, content_hash));
        CREATE INDEX IF NOT EXISTS ix_documents_time ON documents(observed_at);
        CREATE INDEX IF NOT EXISTS ix_documents_source ON documents(source);
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(id UNINDEXED, title, text);
        CREATE TABLE IF NOT EXISTS artifacts (
          id TEXT PRIMARY KEY, dataset_id TEXT, kind TEXT NOT NULL, payload TEXT NOT NULL,
          created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_artifact_kind ON artifacts(kind, created_at);
        CREATE TABLE IF NOT EXISTS audit (
          id TEXT PRIMARY KEY, dataset_id TEXT, action TEXT NOT NULL, payload TEXT NOT NULL,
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
          id TEXT PRIMARY KEY, dataset_id TEXT, kind TEXT NOT NULL, status TEXT NOT NULL,
          progress TEXT NOT NULL, result TEXT, error TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        """)
        # Older AION databases predate dataset scoping. Migrate in place before
        # creating indexes that refer to the new columns.
        for table in ("raw_records", "documents", "artifacts", "audit", "jobs"):
            columns = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
            if "dataset_id" not in columns:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN dataset_id TEXT")
        dataset_columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(datasets)")}
        if "content_hash" not in dataset_columns:
            self.conn.execute("ALTER TABLE datasets ADD COLUMN content_hash TEXT")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_documents_dataset ON documents(dataset_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_artifact_dataset_kind ON artifacts(dataset_id, kind, created_at)")
        self.conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        connection = getattr(self._local, "connection", None)
        if connection is None:
            connection = sqlite3.connect(self._path, check_same_thread=False, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA foreign_keys=ON")
            self._local.connection = connection
            with self._connection_lock:
                self._connections.append(connection)
        return connection

    def add_dataset(self, name: str, source: str, record_count: int, size_bytes: int, content_hash: str | None = None) -> dict:
        if content_hash:
            duplicate = self.conn.execute("SELECT * FROM datasets WHERE content_hash=?", (content_hash,)).fetchone()
            if duplicate:
                return {**dict(duplicate), "duplicate": True}
        dataset_id = str(uuid.uuid4())
        stamp = now()
        self.conn.execute("INSERT INTO datasets (id,name,source,record_count,size_bytes,content_hash,ingested_at) VALUES (?,?,?,?,?,?,?)",
                          (dataset_id, name, source, record_count, size_bytes, content_hash, stamp))
        self.conn.commit()
        return {"id": dataset_id, "name": name, "source": source, "record_count": record_count,
                "size_bytes": size_bytes, "content_hash": content_hash, "ingested_at": stamp, "duplicate": False}

    def list_datasets(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM datasets ORDER BY ingested_at DESC").fetchall()
        return [dict(row) for row in rows]

    def delete_dataset(self, dataset_id: str) -> bool:
        # We manually delete associated data since foreign keys might not be fully configured for all tables yet
        self.conn.execute("DELETE FROM documents_fts WHERE id IN (SELECT id FROM documents WHERE dataset_id=?)", (dataset_id,))
        self.conn.execute("DELETE FROM documents WHERE dataset_id=?", (dataset_id,))
        self.conn.execute("DELETE FROM artifacts WHERE dataset_id=?", (dataset_id,))
        self.conn.execute("DELETE FROM jobs WHERE dataset_id=?", (dataset_id,))
        self.conn.execute("DELETE FROM raw_records WHERE dataset_id=?", (dataset_id,))
        cur = self.conn.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
        self.conn.commit()
        return bool(cur.rowcount)

    def reset_analysis(self, dataset_id: str | None = None) -> None:
        if dataset_id:
            self.conn.execute("DELETE FROM artifacts WHERE dataset_id=?", (dataset_id,))
            self.conn.execute("DELETE FROM jobs WHERE dataset_id=?", (dataset_id,))
        else:
            self.conn.execute("DELETE FROM artifacts")
            self.conn.execute("DELETE FROM jobs")
        self.conn.commit()

    def add_raw(self, source: str, content_hash: str, payload: bytes, dataset_id: str | None = None) -> bool:
        cur = self.conn.execute("INSERT OR IGNORE INTO raw_records (id,dataset_id,source,content_hash,payload,ingested_at) VALUES (?,?,?,?,?,?)",
                                (str(uuid.uuid4()), dataset_id, source, content_hash, payload, now()))
        self.conn.commit()
        return bool(cur.rowcount)

    def add_document(self, doc: dict[str, Any]) -> dict[str, Any]:
        value = dict(doc)
        value.setdefault("id", str(uuid.uuid4()))
        value.setdefault("dataset_id", None)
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
            (id,dataset_id,source,title,text,published_at,observed_at,ingested_at,content_hash,metadata)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            tuple(value[k] if k != "metadata" else json.dumps(value[k]) for k in
                  ("id", "dataset_id", "source", "title", "text", "published_at", "observed_at", "ingested_at", "content_hash", "metadata")))
        if cur.rowcount:
            self.conn.execute("INSERT INTO documents_fts (id,title,text) VALUES (?,?,?)",
                              (value["id"], value["title"], value["text"]))
        self.conn.commit()
        value["inserted"] = bool(cur.rowcount)
        if not value['inserted']:
            row = self.conn.execute('SELECT * FROM documents WHERE source=? AND content_hash=?', (value['source'], value['content_hash'])).fetchone()
            value = {**dict(row), 'metadata': json.loads(row['metadata']), 'inserted': False}
        return value

    def list_documents(self, limit: int = 1000, as_of: str | None = None, query: str | None = None, dataset_id: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT d.* FROM documents d"
        params: list[Any] = []
        predicates = []
        if query:
            sql += " JOIN documents_fts ON d.id=documents_fts.id"
            predicates.append("documents_fts MATCH ?")
            params.append(query)
        if dataset_id:
            predicates.append("d.dataset_id = ?")
            params.append(dataset_id)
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

    def count_documents(self, dataset_id: str | None = None) -> int:
        if dataset_id:
            return self.conn.execute('SELECT COUNT(*) FROM documents WHERE dataset_id=?', (dataset_id,)).fetchone()[0]
        return self.conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0]

    def add_artifact(self, kind: str, payload: dict[str, Any], dataset_id: str | None = None) -> dict[str, Any]:
        artifact_id = str(uuid.uuid4())
        stamp = now()
        value = {"id": artifact_id, "dataset_id": dataset_id, "kind": kind, "payload": payload, "created_at": stamp}
        self.conn.execute("INSERT INTO artifacts (id,dataset_id,kind,payload,created_at) VALUES (?,?,?,?,?)",
                          (artifact_id, dataset_id, kind, json.dumps(payload, default=str), stamp))
        self.conn.commit()
        return value

    def list_artifacts(self, kind: str, limit: int = 100, dataset_id: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM artifacts WHERE kind=?"
        params = [kind]
        if dataset_id:
            sql += " AND dataset_id=?"
            params.append(dataset_id)
        sql += " ORDER BY rowid DESC LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def audit(self, action: str, payload: dict[str, Any], dataset_id: str | None = None) -> None:
        self.conn.execute("INSERT INTO audit (id,dataset_id,action,payload,created_at) VALUES (?,?,?,?,?)",
                          (str(uuid.uuid4()), dataset_id, action, json.dumps(payload, default=str), now()))
        self.conn.commit()

    def list_audit(self, limit: int = 100, dataset_id: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM audit"
        params = []
        if dataset_id:
            sql += " WHERE dataset_id=?"
            params.append(dataset_id)
        sql += " ORDER BY rowid DESC LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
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

    def create_job(self, kind: str, dataset_id: str | None = None) -> dict:
        job_id, stamp = str(uuid.uuid4()), now()
        self.conn.execute("INSERT INTO jobs (id,dataset_id,kind,status,progress,result,error,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                          (job_id, dataset_id, kind, "queued", "queued", None, None, stamp, stamp))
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
