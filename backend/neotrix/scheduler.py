"""Bounded polling of user-configured public feeds and APIs."""

from __future__ import annotations

import asyncio

from apscheduler.schedulers.background import BackgroundScheduler

from .config import DB_PATH
from .perception import ingest_url
from .storage import Store

scheduler = BackgroundScheduler(timezone="UTC", job_defaults={"coalesce": True, "max_instances": 1})


async def refresh(store: Store, source: dict) -> dict:
    try:
        documents = await ingest_url(store, source["url"], source["name"])
        inserted = sum(bool(doc["inserted"]) for doc in documents)
        store.set_watermark(source["name"], source["url"])
        store.record_source_poll(source["id"], inserted=inserted)
        return {"status": "ok", "records": len(documents), "inserted": inserted}
    except Exception as exc:  # noqa: BLE001 - keep source health without exposing response payloads
        store.record_source_poll(source["id"], error_type=type(exc).__name__)
        store.dead_letter(source["name"], type(exc).__name__, source["url"])
        return {"status": "failed", "error_type": type(exc).__name__}


def poll(source: dict) -> None:
    store = Store(DB_PATH)
    try:
        asyncio.run(refresh(store, source))
    finally:
        store.close()


def schedule(source: dict) -> None:
    scheduler.add_job(poll, "interval", seconds=source["interval_seconds"],
                      args=[source], id=source["id"], replace_existing=True)


def start(sources: list[dict]) -> None:
    for source in sources:
        if source["enabled"]:
            schedule(source)
    if not scheduler.running:
        scheduler.start()


def stop() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)


def unschedule(source_id: str) -> None:
    if scheduler.get_job(source_id):
        scheduler.remove_job(source_id)
