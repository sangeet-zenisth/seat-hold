import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import monotonic

from booking import Booking, BookingService, Hold, HoldUnavailable


class BookingServiceTests(unittest.TestCase):
    burst_attempts = 3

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

    def run_burst(self, operation, requests):
        timeout = 10
        start = Barrier(len(requests), timeout=timeout)
        completed = Queue()

        def worker(request):
            try:
                start.wait()
                result = operation(*request)
            except Exception as error:
                completed.put((request, None, error))
            else:
                completed.put((request, result, None))

        deadline = monotonic() + timeout
        # A stuck worker must not keep the test runner alive past the deadline.
        for request in requests:
            Thread(target=worker, args=(request,), daemon=True).start()

        outcomes = []
        for _ in requests:
            try:
                outcomes.append(completed.get(timeout=max(0, deadline - monotonic())))
            except Empty:
                self.fail(
                    f"{len(outcomes)} of {len(requests)} {operation.__name__} requests "
                    f"finished within {timeout}s"
                )

        for _, _, error in outcomes:
            if error is not None:
                raise error
        return [(request, result) for request, result, _ in outcomes]

    def hold_burst(self, seat_count):
        service = self.service(seat_count=seat_count, clock=lambda: self.opening)
        responses = {f"user-{number}": [] for number in range(2 * seat_count)}
        requests = [(user,) for user in responses] * self.burst_attempts
        for (user,), result in self.run_burst(service.hold, requests):
            responses[user].append(result)
        return service, responses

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

    def test_another_user_can_claim_the_seat_exactly_at_expiry(self):
        service = self.service(seat_count=1)
        self.now += timedelta(microseconds=1)
        original = service.hold("alice")
        self.now = original.expires_at - timedelta(microseconds=1)

        self.assertIs(service.hold("bob"), HoldUnavailable.FULL)

        self.now = original.expires_at
        replacement = service.hold("bob")

        self.assertIsInstance(replacement, Hold)
        self.assertEqual(replacement.seat_id, original.seat_id)

    def test_same_user_gets_a_new_hold_after_expiry(self):
        service = self.service(seat_count=1)
        original = service.hold("alice")
        self.now = original.expires_at - timedelta(microseconds=1)

        self.assertEqual(service.hold("alice"), original)

        self.now = original.expires_at + timedelta(seconds=1)
        replacement = service.hold("alice")

        self.assertIsInstance(replacement, Hold)
        self.assertEqual(replacement.seat_id, original.seat_id)
        self.assertNotEqual(replacement.hold_id, original.hold_id)
        self.assertEqual(replacement.expires_at, self.now + timedelta(minutes=5))

    def test_confirms_a_hold_just_before_expiry(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")
        self.now = hold.expires_at - timedelta(microseconds=1)

        booking = service.confirm("alice", hold.hold_id)

        self.assertEqual(booking, Booking(hold.seat_id, hold.hold_id))

    def test_rejects_confirmation_at_the_expiry_deadline(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")
        self.now = hold.expires_at

        self.assertIsNone(service.confirm("alice", hold.hold_id))
        self.assertEqual(service.hold("bob").seat_id, hold.seat_id)

    def test_rejects_confirmation_by_a_different_user(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")

        self.assertIsNone(service.confirm("bob", hold.hold_id))
        self.assertEqual(service.hold("alice"), hold)

    def test_rejects_a_stale_hold_id_when_the_same_user_has_a_new_hold(self):
        service = self.service(seat_count=1)
        original = service.hold("alice")
        self.now = original.expires_at
        replacement = service.hold("alice")

        self.assertIsNone(service.confirm("alice", original.hold_id))
        self.assertEqual(service.hold("alice"), replacement)

    def test_repeat_confirmation_returns_the_original_booking_after_expiry(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")
        service.confirm("alice", hold.hold_id)
        self.now = hold.expires_at + timedelta(seconds=1)

        self.assertEqual(
            service.confirm("alice", hold.hold_id), Booking(hold.seat_id, hold.hold_id)
        )

    def test_hold_returns_the_existing_booking_when_another_seat_is_available(self):
        service = self.service(seat_count=2)
        hold = service.hold("alice")
        booking = service.confirm("alice", hold.hold_id)
        self.now = hold.expires_at + timedelta(seconds=1)

        self.assertEqual(service.hold("alice"), booking)
        self.assertNotEqual(service.hold("bob").seat_id, hold.seat_id)

    def test_status_returns_the_active_hold_with_its_original_deadline(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")
        self.now = hold.expires_at - timedelta(microseconds=1)

        self.assertEqual(service.check_status("alice"), hold)

    def test_status_returns_the_confirmed_booking_after_the_original_deadline(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")
        service.confirm("alice", hold.hold_id)
        self.now = hold.expires_at + timedelta(seconds=1)

        self.assertEqual(service.check_status("alice"), Booking(hold.seat_id, hold.hold_id))

    def test_status_is_empty_for_absent_or_expired_holds(self):
        service = self.service(seat_count=1)
        hold = service.hold("alice")

        with self.subTest("absent"):
            self.assertIsNone(service.check_status("bob"))

        self.now = hold.expires_at
        with self.subTest("expired"):
            self.assertIsNone(service.check_status("alice"))

    def test_concurrent_holds_allocate_each_seat_and_user_at_most_once(self):
        seat_count = 3
        _, responses = self.hold_burst(seat_count)

        holds = {}
        for user, results in responses.items():
            result = results[0]
            self.assertEqual(results, [result] * self.burst_attempts, user)
            if isinstance(result, Hold):
                self.assertTrue(result.hold_id)
                self.assertEqual(result.expires_at, self.opening + timedelta(minutes=5))
                holds[user] = result
            else:
                self.assertIs(result, HoldUnavailable.FULL)

        self.assertCountEqual(
            [hold.seat_id for hold in holds.values()], range(1, seat_count + 1)
        )
        self.assertEqual(len({hold.hold_id for hold in holds.values()}), seat_count)
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute(
                "SELECT seat_id, state, user_id, hold_id, expires_at FROM seats"
            ).fetchall()
        self.assertCountEqual(
            rows,
            [
                (
                    hold.seat_id,
                    "held",
                    user,
                    hold.hold_id,
                    hold.expires_at.isoformat(timespec="microseconds"),
                )
                for user, hold in holds.items()
            ],
        )

    def test_concurrent_confirmation_retries_return_one_booking_per_user_and_seat(self):
        seat_count = 3
        service, responses = self.hold_burst(seat_count)
        expected = {}
        for user, results in responses.items():
            hold = results[0]
            if isinstance(hold, Hold):
                expected[user] = Booking(hold.seat_id, hold.hold_id)
        self.assertEqual(len(expected), seat_count)

        requests = [(user, booking.hold_id) for user, booking in expected.items()]
        results = self.run_burst(service.confirm, requests * self.burst_attempts)

        for (user, _), booking in results:
            self.assertEqual(booking, expected[user], user)
        self.assertCountEqual(
            [booking.seat_id for booking in expected.values()], range(1, seat_count + 1)
        )
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute(
                "SELECT seat_id, state, user_id, hold_id FROM seats"
            ).fetchall()
        self.assertCountEqual(
            rows,
            [
                (booking.seat_id, "confirmed", user, booking.hold_id)
                for user, booking in expected.items()
            ],
        )
