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


@dataclass(frozen=True)
class Booking:
    seat_id: int
    hold_id: str


class HoldUnavailable(Enum):
    CLOSED = "closed"
    FULL = "full"


class BookingService:
    """Manage seat reservations for a single event stored in a SQLite file.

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

    def hold(self, user_id: str) -> Hold | Booking | HoldUnavailable:
        with closing(sqlite3.connect(self._database)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            now = self._clock().astimezone(UTC)
            if now < self._opens_at:
                return HoldUnavailable.CLOSED

            # Fixed-width UTC timestamps sort chronologically as text.
            now_timestamp = now.isoformat(timespec="microseconds")
            existing = self._find_reservation(connection, user_id, now_timestamp)
            if existing is not None:
                return existing

            available = connection.execute(
                """
                SELECT seat_id FROM seats
                WHERE state = 'available'
                   OR (state = 'held' AND expires_at <= ?)
                ORDER BY seat_id LIMIT 1
                """,
                (now_timestamp,),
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

    def confirm(self, user_id: str, hold_id: str) -> Booking | None:
        """Confirm the matching hold, or return None if it cannot be confirmed."""
        with closing(sqlite3.connect(self._database)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            now = self._clock().astimezone(UTC)
            now_timestamp = now.isoformat(timespec="microseconds")
            existing = connection.execute(
                """
                SELECT seat_id, state FROM seats
                WHERE user_id = ? AND hold_id = ?
                  AND (state = 'confirmed' OR (state = 'held' AND expires_at > ?))
                """,
                (user_id, hold_id, now_timestamp),
            ).fetchone()
            if existing is None:
                return None

            seat_id, state = existing
            if state == "held":
                connection.execute(
                    "UPDATE seats SET state = 'confirmed' WHERE seat_id = ?", (seat_id,)
                )
        return Booking(seat_id, hold_id)

    def check_status(self, user_id: str) -> Hold | Booking | None:
        """Return the user's active hold or confirmed booking, if any."""
        with closing(sqlite3.connect(self._database)) as connection:
            now = self._clock().astimezone(UTC)
            now_timestamp = now.isoformat(timespec="microseconds")
            return self._find_reservation(connection, user_id, now_timestamp)

    @staticmethod
    def _find_reservation(
        connection: sqlite3.Connection, user_id: str, now_timestamp: str
    ) -> Hold | Booking | None:
        existing = connection.execute(
            """
            SELECT seat_id, hold_id, expires_at, state FROM seats
            WHERE user_id = ?
              AND (state = 'confirmed' OR (state = 'held' AND expires_at > ?))
            """,
            (user_id, now_timestamp),
        ).fetchone()
        if existing is None:
            return None

        seat_id, hold_id, expires_at, state = existing
        if state == "confirmed":
            return Booking(seat_id, hold_id)
        return Hold(seat_id, hold_id, datetime.fromisoformat(expires_at))
