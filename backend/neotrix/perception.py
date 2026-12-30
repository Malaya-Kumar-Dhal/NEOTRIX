"""Bounded ingestion with provenance, exact deduplication and dead letters."""
import asyncio
import csv
import hashlib
import io
import ipaddress
import json
import re
import socket
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from .storage import Store, now


def normalize_time(value):
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            from email.utils import parsedate_to_datetime
            try:
                dt = parsedate_to_datetime(raw)
            except (TypeError, ValueError):
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def _extract_rows(filename: str, data: bytes):
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        # Keep CSV row memory bounded by the current record instead of creating a
        # second full decoded text buffer plus a list of every parsed dictionary.
        text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="")
        return csv.DictReader(text)
    if suffix == ".jsonl":
        text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="")
        return (json.loads(line) for line in text if line.strip())
    if suffix == ".json":
        obj = json.loads(data.decode("utf-8-sig"))
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for key in ("items", "results", "data", "records"):
                if isinstance(obj.get(key), list):
                    return obj[key]
        return [obj]
    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        rows = ws.values
        headers = [str(x) if x is not None else f"column_{i}" for i, x in enumerate(next(rows))]
        return [dict(zip(headers, row)) for row in rows]
    if suffix == ".parquet":
        import pyarrow.parquet as pq
        return pq.read_table(io.BytesIO(data)).to_pylist()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return [{"title": filename, "text": "\n".join(page.extract_text() or "" for page in reader.pages)}]
    if suffix in {".txt", ".md"}:
        return [{"title": filename, "text": data.decode("utf-8-sig")}]
    if suffix in {".xml", ".rss", ".atom"}:
        root = ET.fromstring(data)
        entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        result = []
        for entry in entries:
            def get(*names, entry=entry):
                for name in names:
                    item = entry.find(name)
                    if item is not None and item.text:
                        return item.text.strip()
                return None
            atom_link = entry.find("{http://www.w3.org/2005/Atom}link[@rel='alternate']")
            if atom_link is None:
                atom_link = entry.find("{http://www.w3.org/2005/Atom}link")
            result.append({"title": get("title", "{http://www.w3.org/2005/Atom}title") or "Untitled",
                           "text": get("description", "{http://www.w3.org/2005/Atom}summary", "{http://www.w3.org/2005/Atom}content") or "",
                           "published_at": get("pubDate", "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated"),
                           "url": get("link") or (atom_link.get("href") if atom_link is not None else None)})
        return result
    raise ValueError(f"Unsupported file format: {suffix}")


def _text(row):
    if isinstance(row, str):
        return row
    for key in ("text", "content", "body", "description", "abstract", "summary"):
        if row.get(key):
            return str(row[key])
    return "\n".join(f"{key}: {value}" for key, value in row.items() if value is not None)


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9-]{3,}", text.lower())
    stop = {"about", "after", "before", "their", "there", "these", "those", "which", "with", "from", "have", "this", "that", "were", "will"}
    counts = {word: words.count(word) for word in set(words) if word not in stop}
    return sorted(counts, key=lambda x: (-counts[x], x))[:12]


def ingest_bytes(store: Store, filename: str, data: bytes, source: str | None = None, dataset_id: str | None = None) -> list[dict]:
    source = source or filename
    digest = hashlib.sha256(data).hexdigest()
    store.add_raw(source, digest, data, dataset_id=dataset_id)
    try:
        rows = _extract_rows(filename, data)
    except Exception as exc:
        store.dead_letter(source, str(exc), filename)
        raise
    output = []
    row_count = 0
    try:
        for index, raw in enumerate(rows):
            row_count = index + 1
            try:
                row = raw if isinstance(raw, dict) else {"text": str(raw)}
                body = _text(row).strip()
                if not body:
                    continue
                title = str(row.get("title") or row.get("name") or f"{filename} row {index + 1}")
                published_at = normalize_time(next((row[k] for k in ("published_at", "published", "publication_date", "date", "timestamp", "pubDate") if row.get(k)), None))
                observed_at = normalize_time(row.get("observed_at")) or now()
                # Include the complete normalized row. Two source rows can share a
                # title/body/date while still representing distinct observations
                # (for example, different coordinates, magnitudes, or event IDs).
                # Exact row repeats remain deduplicated by the stable JSON digest.
                content_hash = hashlib.sha256(json.dumps(
                    {'row': row, 'title': title, 'text': body, 'published_at': published_at,
                     'observed_at': normalize_time(row.get('observed_at'))},
                    sort_keys=True, default=str, separators=(",", ":")
                ).encode('utf-8')).hexdigest()
                metadata = {"row": index, "file": filename, "keywords": _keywords(body),
                            "missing_fields": [k for k, v in row.items() if v is None or v == ""],
                            "fields": list(row)}
                if row.get("url"):
                    metadata["url"] = str(row["url"])
                doc = store.add_document({"dataset_id": dataset_id, "source": source, "title": title, "text": body,
                                          "published_at": published_at, "observed_at": observed_at,
                                          "ingested_at": now(), "content_hash": content_hash,
                                          "metadata": metadata})
                output.append(doc)
            except Exception as exc:  # noqa: BLE001 - preserve failed source rows in dead letters
                store.dead_letter(source, str(exc), json.dumps(raw, default=str))
    except Exception as exc:
        # Streaming JSONL/CSV decoders can fail after earlier rows were written.
        # Record the source-level parse failure and surface it to the upload API.
        store.dead_letter(source, str(exc), filename)
        raise
    store.audit("ingest", {"source": source, "records": row_count, "documents": len(output),
                            "inserted": sum(d["inserted"] for d in output)}, dataset_id=dataset_id)
    return output


async def download_public(url: str) -> tuple[bytes, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP(S) URLs are accepted")
    if not parsed.hostname:
        raise ValueError("URL must have a host")
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    if not addresses or any(not ipaddress.ip_address(addr[4][0]).is_global for addr in addresses):
        raise ValueError("Only public internet destinations are accepted")
    import aiohttp
    class PinnedResolver(aiohttp.abc.AbstractResolver):
        async def resolve(self, host, port=0, family=socket.AF_INET):
            return [{"hostname": host, "host": item[4][0], "port": port, "family": item[0], "proto": item[2], "flags": 0} for item in addresses]
        async def close(self):
            return None
    connector = aiohttp.TCPConnector(resolver=PinnedResolver(), use_dns_cache=False)
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=15), headers={"User-Agent": "NEOTRIX/0.1 research client"}) as client:
        for attempt in range(3):
            async with client.get(url, allow_redirects=False) as response:
                if response.status in {429, 503} and attempt < 2:
                    retry_after = response.headers.get("Retry-After", "1")
                    delay = min(5, max(1, int(retry_after))) if retry_after.isdigit() else 1
                else:
                    response.raise_for_status()
                    chunks, size = [], 0
                    async for chunk in response.content.iter_chunked(65536):
                        size += len(chunk)
                        if size > 20 * 1024 * 1024:
                            raise ValueError("Remote response exceeds 20 MB")
                        chunks.append(chunk)
                    data = b"".join(chunks)
                    media = response.headers.get("content-type", "").lower()
                    break
            await asyncio.sleep(delay)
    suffix = ".rss" if ("xml" in media or "rss" in media or "atom" in media) else ".json" if "json" in media else ".txt"
    return data, suffix


async def ingest_url(store: Store, url: str, source: str | None = None) -> list[dict]:
    data, suffix = await download_public(url)
    parsed = urlparse(url)
    return ingest_bytes(store, parsed.path.rsplit("/", 1)[-1] + suffix, data, source or url)
