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
        CREATE TABLE IF NOT EXISTS source_polls (
          id TEXT PRIMARY KEY, source_id TEXT NOT NULL, status TEXT NOT NULL,
          inserted INTEGER NOT NULL, error_type TEXT, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_source_polls_source ON source_polls(source_id, created_at);
        CREATE TABLE IF NOT EXISTS feedback (
          id TEXT PRIMARY KEY, target_kind TEXT NOT NULL, target_id TEXT NOT NULL,
          rating INTEGER NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_feedback_target ON feedback(target_kind, target_id);
        CREATE TABLE IF NOT EXISTS ranking_configs (
          version INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL,
          active INTEGER NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, dataset_id TEXT, kind TEXT NOT NULL, status TEXT NOT NULL,
          progress TEXT NOT NULL, result TEXT, error TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        """)
        # Older NEOTRIX databases predate dataset scoping. Migrate in place before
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
        """Remove a dataset and scrub/rebuild every intelligence snapshot using it."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if not self.conn.execute("SELECT 1 FROM datasets WHERE id=?", (dataset_id,)).fetchone():
                self.conn.rollback()
                return False
            doc_ids = {row[0] for row in self.conn.execute(
                "SELECT id FROM documents WHERE dataset_id=?", (dataset_id,))}
            self.conn.execute("DELETE FROM documents_fts WHERE id IN (SELECT id FROM documents WHERE dataset_id=?)", (dataset_id,))
            self.conn.execute("DELETE FROM documents WHERE dataset_id=?", (dataset_id,))
            self.conn.execute("DELETE FROM raw_records WHERE dataset_id=?", (dataset_id,))
            # Preserve audits and approved/build artifacts; flag their provenance.
            self.conn.execute("UPDATE audit SET payload=json_set(payload,'$.source_deleted',1,'$.deleted_dataset_id',?) WHERE dataset_id=?", (dataset_id, dataset_id))
            self.conn.execute("UPDATE artifacts SET payload=json_set(payload,'$.source_deleted',1,'$.deleted_dataset_id',?) WHERE dataset_id=? AND kind IN ('solutions','solution_builds','forge_builds','forge_apps','forge_app_runs','council_investigations')", (dataset_id, dataset_id))
            # Drop dataset-scoped derived snapshots. The subsequent global scrub below
            # handles combined snapshots without losing surviving evidence.
            self.conn.execute("DELETE FROM artifacts WHERE dataset_id=? AND kind NOT IN ('solutions','solution_builds','forge_builds','forge_apps','forge_app_runs','council_investigations')", (dataset_id,))
            # Global snapshots can contain evidence from several datasets. Remove dead IDs
            # and rebuild derived records from surviving SQLite evidence after commit.
            self.conn.execute("UPDATE jobs SET status='cancelled',progress='source dataset deleted',updated_at=? WHERE dataset_id=? AND status IN ('queued','running','paused')", (now(), dataset_id))
            self.conn.execute("DELETE FROM jobs WHERE dataset_id=?", (dataset_id,))
            cur = self.conn.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
            for row in self.conn.execute("SELECT id,kind,payload FROM artifacts WHERE dataset_id IS NULL AND kind IN ('signals','clusters','stream_clusters','graph','forecasts','opportunities','ai_insights','runs')").fetchall():
                payload = json.loads(row['payload'])
                if row['kind'] == 'graph':
                    payload['items'] = {**payload.get('items', {}), 'nodes': [n for n in payload.get('items', {}).get('nodes', []) if not (set(n.get('evidence_ids', [])) & doc_ids)], 'edges': [e for e in payload.get('items', {}).get('edges', []) if not (set(e.get('evidence_ids', [])) & doc_ids)]}
                elif isinstance(payload.get('items'), list):
                    payload['items'] = [item for item in payload['items'] if not (set(item.get('evidence_ids', [])) & doc_ids)]
                self.conn.execute("UPDATE artifacts SET payload=? WHERE id=?", (json.dumps(payload, default=str), row['id']))
            self.conn.commit()
            return bool(cur.rowcount)
        except Exception:
            self.conn.rollback()
            raise

    def reset_analysis(self, dataset_id: str | None = None) -> None:
        if dataset_id:
            self.conn.execute("DELETE FROM artifacts WHERE dataset_id=?", (dataset_id,))
            self.conn.execute("DELETE FROM jobs WHERE dataset_id=?", (dataset_id,))
        else:
            self.conn.execute("DELETE FROM artifacts")
            self.conn.execute("DELETE FROM jobs")
        self.conn.commit()

    def clear_run_history(self) -> int:
        """Clear analysis run summaries while preserving audit and approved artifacts."""
        cur = self.conn.execute("DELETE FROM artifacts WHERE kind='runs'")
        self.conn.commit()
        return cur.rowcount

    def clear_finished_jobs(self) -> int:
        """Clear terminal job history without interrupting queued or active work."""
        cur = self.conn.execute("DELETE FROM jobs WHERE status IN ('completed','failed','cancelled')")
        self.conn.commit()
        return cur.rowcount

    def clear_engineering_history(self) -> dict[str, int]:
        """Clear visible engineering history while leaving active jobs untouched."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            jobs = self.conn.execute(
                "DELETE FROM jobs WHERE status IN ('completed','failed','cancelled')").rowcount
            runs = self.conn.execute("DELETE FROM artifacts WHERE kind='runs'").rowcount
            audits = self.conn.execute("DELETE FROM audit").rowcount
            self.conn.commit()
            return {"jobs": jobs, "runs": runs, "audit": audits}
        except Exception:
            self.conn.rollback()
            raise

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
        sql += (" ORDER BY bm25(documents_fts), d.observed_at DESC LIMIT ?" if query else
                " ORDER BY d.observed_at DESC LIMIT ?")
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

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        return dict(row) if row else None

    def update_source(self, source_id: str, *, interval_seconds: int, enabled: bool) -> dict[str, Any] | None:
        self.conn.execute("UPDATE sources SET interval_seconds=?, enabled=? WHERE id=?",
                          (interval_seconds, int(enabled), source_id))
        self.conn.commit()
        return self.get_source(source_id)

    def record_source_poll(self, source_id: str, *, inserted: int = 0, error_type: str | None = None) -> None:
        self.conn.execute("INSERT INTO source_polls VALUES (?,?,?,?,?,?)",
                          (str(uuid.uuid4()), source_id, "failed" if error_type else "ok",
                           inserted, error_type, now()))
        self.conn.commit()

    def source_history(self, source_id: str, limit: int = 20) -> dict[str, Any]:
        rows = [dict(row) for row in self.conn.execute(
            "SELECT status,inserted,error_type,created_at FROM source_polls WHERE source_id=? "
            "ORDER BY created_at DESC LIMIT ?", (source_id, max(1, min(limit, 100))))]
        successes = sum(row["status"] == "ok" for row in rows)
        return {"source_id": source_id, "recent": rows,
                "reliability": round(successes / len(rows), 3) if rows else None,
                "last_checked_at": rows[0]["created_at"] if rows else None,
                "last_status": rows[0]["status"] if rows else "not_checked"}

    def add_feedback(self, target_kind: str, target_id: str, rating: int, note: str = "") -> dict[str, Any]:
        if target_kind not in {"document", "signal", "cluster", "forecast", "opportunity", "solution"}:
            raise ValueError("Unsupported feedback target")
        if rating not in {-1, 0, 1} or len(target_id) > 200 or len(note) > 1000:
            raise ValueError("Feedback is outside allowed bounds")
        if target_kind == "document":
            exists = self.conn.execute("SELECT 1 FROM documents WHERE id=?", (target_id,)).fetchone() is not None
        else:
            artifact_kind = {"signal": "signals", "cluster": "clusters", "forecast": "forecasts",
                             "opportunity": "opportunities", "solution": "solutions"}[target_kind]
            exists = any(item.get("id") == target_id for artifact in self.list_artifacts(artifact_kind, 100)
                         for item in (artifact["payload"].get("items") or []))
        if not exists:
            raise ValueError("Feedback target does not exist")
        value = {"id": str(uuid.uuid4()), "target_kind": target_kind, "target_id": target_id,
                 "rating": rating, "note": note, "created_at": now()}
        self.conn.execute("INSERT INTO feedback VALUES (?,?,?,?,?,?)", tuple(value.values()))
        self.conn.commit()
        return value

    def list_feedback(self, target_kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT * FROM feedback"
        params: list[Any] = []
        if target_kind:
            query += " WHERE target_kind=?"
            params.append(target_kind)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(max(1, min(limit, 1000)))
        return [dict(row) for row in self.conn.execute(query, params)]

    def active_ranking_config(self) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM ranking_configs WHERE active=1 ORDER BY version DESC LIMIT 1").fetchone()
        return {"version": row["version"], **json.loads(row["payload"])} if row else {
            "version": 0, "retrieval_feedback_weight": 0.0}

    def save_ranking_config(self, retrieval_feedback_weight: float) -> dict[str, Any]:
        if not 0 <= retrieval_feedback_weight <= .05:
            raise ValueError("Feedback weight must be between 0 and 0.05")
        self.conn.execute("UPDATE ranking_configs SET active=0")
        self.conn.execute("INSERT INTO ranking_configs (payload,active,created_at) VALUES (?,?,?)",
                          (json.dumps({"retrieval_feedback_weight": retrieval_feedback_weight}), 1, now()))
        self.conn.commit()
        return self.active_ranking_config()

    def rollback_ranking_config(self, version: int) -> dict[str, Any]:
        row = self.conn.execute("SELECT payload FROM ranking_configs WHERE version=?", (version,)).fetchone()
        if row is None:
            raise ValueError("Unknown ranking configuration version")
        return self.save_ranking_config(json.loads(row["payload"])["retrieval_feedback_weight"])

    def feedback_ratings(self, target_kind: str) -> dict[str, float]:
        rows = self.conn.execute("SELECT target_id,AVG(rating) AS rating FROM feedback WHERE target_kind=? "
                                 "GROUP BY target_id", (target_kind,)).fetchall()
        return {row["target_id"]: float(row["rating"]) for row in rows}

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
