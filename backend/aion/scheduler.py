"""Bounded polling of user-configured public feeds and APIs."""

from __future__ import annotations

import asyncio

from apscheduler.schedulers.background import BackgroundScheduler

from .config import DB_PATH
from .perception import ingest_url
from .storage import Store

scheduler = BackgroundScheduler(timezone="UTC", job_defaults={"coalesce": True, "max_instances": 1})


def poll(source: dict) -> None:
    store = Store(DB_PATH)
    try:
        asyncio.run(ingest_url(store, source["url"], source["name"]))
        store.set_watermark(source["name"], source["url"])
    except Exception as exc:  # noqa: BLE001 - scheduled jobs must record failures and continue
        store.dead_letter(source["name"], str(exc), source["url"])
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
