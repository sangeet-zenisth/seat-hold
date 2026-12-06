import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from booking import BookingService, Hold, HoldUnavailable


class BookingServiceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "booking.db"
        self.opening = datetime(2026, 1, 15, 4, 30, tzinfo=UTC)
        self.now = self.opening

    def service(self, *, clock=None, **options):
        return BookingService(
            self.database,
            date(2026, 1, 15),
            "Asia/Kolkata",
            clock=clock if clock is not None else lambda: self.now,
            **options,
        )

    def test_assigns_seat_at_opening_for_five_minutes(self):
        hold = self.service().hold("alice")

        self.assertIsInstance(hold, Hold)
        self.assertIn(hold.seat_id, range(1, 501))
        self.assertTrue(hold.hold_id)
        self.assertEqual(hold.expires_at, self.opening + timedelta(minutes=5))

    def test_reinitializing_preserves_the_seeded_inventory_and_hold(self):
        hold = self.service().hold("alice")

        self.service()

        with closing(sqlite3.connect(self.database)) as connection:
            seat_count = connection.execute("SELECT COUNT(*) FROM seats").fetchone()[0]
            stored_hold = connection.execute(
                "SELECT state, user_id, hold_id FROM seats WHERE seat_id = ?",
                (hold.seat_id,),
            ).fetchone()
        self.assertEqual(seat_count, 500)
        self.assertEqual(stored_hold, ("held", "alice", hold.hold_id))

    def test_retry_returns_the_same_hold_and_original_deadline(self):
        service = self.service()
        original = service.hold("alice")
        self.now += timedelta(minutes=2)

        retry = service.hold("alice")

        self.assertEqual(retry, original)

    def test_hold_samples_clock_once_with_the_write_transaction_open(self):
        samples = []

        def clock():
            with closing(sqlite3.connect(self.database, timeout=0)) as competitor:
                with self.assertRaises(sqlite3.OperationalError) as error:
                    competitor.execute("BEGIN IMMEDIATE")
                self.assertEqual(error.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
            samples.append(self.now)
            return self.now

        self.service(clock=clock).hold("alice")

        self.assertEqual(samples, [self.opening])

    def test_hold_just_before_opening_leaves_all_seats_available(self):
        service = self.service()
        self.now = self.opening - timedelta(microseconds=1)

        self.assertIs(service.hold("alice"), HoldUnavailable.CLOSED)
        with closing(sqlite3.connect(self.database)) as connection:
            occupied = connection.execute(
                "SELECT COUNT(*) FROM seats WHERE state != 'available'"
            ).fetchone()[0]
        self.assertEqual(occupied, 0)

    def test_hold_returns_full_after_inventory_is_exhausted(self):
        service = self.service(seat_count=2)
        first = service.hold("alice")
        second = service.hold("bob")
        self.assertIsInstance(first, Hold)
        self.assertIsInstance(second, Hold)
        self.assertNotEqual(first.seat_id, second.seat_id)

        self.assertIs(service.hold("carol"), HoldUnavailable.FULL)

    def test_hold_stops_returning_existing_hold_at_its_deadline(self):
        service = self.service(seat_count=1)
        self.now += timedelta(microseconds=1)
        original = service.hold("alice")
        self.now = original.expires_at - timedelta(microseconds=1)

        self.assertEqual(service.hold("alice"), original)

        self.now = original.expires_at
        self.assertIs(service.hold("alice"), HoldUnavailable.FULL)
