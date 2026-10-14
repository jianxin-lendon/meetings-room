"""Background worker: fires meeting reminders and closes finished bookings."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging

from sqlalchemy import select

from ..config import get_settings
from ..database import SessionLocal
from ..models import BOOKING_ACTIVE_STATUSES, Booking
from . import bookings as booking_service
from . import notifications

logger = logging.getLogger("mrms.worker")


def tick() -> dict:
    """One synchronous pass; safe to call from tests and from the async loop."""
    summary = {"completed": 0, "reminders": 0, "delivered": 0}
    with SessionLocal() as db:
        summary["completed"] = booking_service.auto_complete(db)
        moment = dt.datetime.now()
        horizon = moment + dt.timedelta(days=1)
        due = db.scalars(
            select(Booking).where(
                Booking.status.in_(BOOKING_ACTIVE_STATUSES),
                Booking.reminder_sent_at.is_(None),
                Booking.start_time > moment,
                Booking.start_time <= horizon,
            )
        ).all()
        for booking in due:
            fire_at = booking.start_time - dt.timedelta(minutes=booking.reminder_minutes or 0)
            if fire_at <= moment:
                notifications.schedule_reminder(db, booking)
                booking.reminder_sent_at = moment
                summary["reminders"] += 1
        if summary["reminders"]:
            db.commit()
        summary["delivered"] = notifications.flush_pending(db)
    return summary


class ReminderWorker:
    """Periodic asyncio task wrapper around the synchronous tick function."""

    def __init__(self, interval: int | None = None):
        self.interval = interval or get_settings().reminder_poll_seconds
        self._task = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if not get_settings().reminder_worker_enabled:
            logger.info("reminder worker disabled by configuration")
            return
        self._task = asyncio.create_task(self._run())
        logger.info("reminder worker started (interval=%ss)", self.interval)

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await asyncio.to_thread(tick)
            except Exception:  # pragma: no cover - defensive
                logger.exception("reminder worker tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval)
            except asyncio.TimeoutError:
                continue

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except Exception:  # pragma: no cover - shutdown path
                pass
            self._task = None
