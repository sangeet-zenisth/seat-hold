import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import Enum
from os import PathLike
from uuid import uuid4
from zoneinfo import ZoneInfo


DEFAULT_SEAT_COUNT = 500
HOLD_DURATION = timedelta(minutes=5)


@dataclass(frozen=True)
class Hold:
    seat_id: int
    hold_id: str
    expires_at: datetime


class HoldUnavailable(Enum):
    CLOSED = "closed"
    FULL = "full"


class BookingService:
    """Hold seats for a single event stored in a SQLite file.

    An injected clock must return timezone-aware datetimes.
    """

    def __init__(
        self,
        database: str | PathLike[str],
        event_date: date,
        event_timezone: str,
        *,
        clock: Callable[[], datetime] | None = None,
        seat_count: int = DEFAULT_SEAT_COUNT,
    ) -> None:
        self._database = database
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)
        self._opens_at = datetime.combine(
            event_date, time(10), tzinfo=ZoneInfo(event_timezone)
        ).astimezone(UTC)
        with closing(sqlite3.connect(self._database)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS seats (
                    seat_id INTEGER PRIMARY KEY,
                    state TEXT NOT NULL DEFAULT 'available',
                    user_id TEXT,
                    hold_id TEXT,
                    expires_at TEXT
                )
            """)
            connection.executemany(
                """
                INSERT INTO seats (seat_id) VALUES (?)
                ON CONFLICT(seat_id) DO NOTHING
                """,
                ((seat_id,) for seat_id in range(1, seat_count + 1)),
            )

    def hold(self, user_id: str) -> Hold | HoldUnavailable:
        with closing(sqlite3.connect(self._database)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            now = self._clock().astimezone(UTC)
            if now < self._opens_at:
                return HoldUnavailable.CLOSED

            # Fixed-width UTC timestamps sort chronologically as text.
            existing = connection.execute(
                """
                SELECT seat_id, hold_id, expires_at FROM seats
                WHERE state = 'held' AND user_id = ? AND expires_at > ?
                """,
                (user_id, now.isoformat(timespec="microseconds")),
            ).fetchone()
            if existing is not None:
                seat_id, hold_id, expires_at = existing
                return Hold(seat_id, hold_id, datetime.fromisoformat(expires_at))

            available = connection.execute(
                """
                SELECT seat_id FROM seats
                WHERE state = 'available'
                ORDER BY seat_id LIMIT 1
                """
            ).fetchone()
            if available is None:
                return HoldUnavailable.FULL

            seat_id = available[0]
            hold_id = uuid4().hex
            expires_at = now + HOLD_DURATION
            connection.execute(
                """
                UPDATE seats SET state = 'held', user_id = ?, hold_id = ?, expires_at = ?
                WHERE seat_id = ?
                """,
                (user_id, hold_id, expires_at.isoformat(timespec="microseconds"), seat_id),
            )
        return Hold(seat_id, hold_id, expires_at)
