# Seat booking design

At 10:00 in the event’s configured time zone, booking opens for 500 seats. The service assigns seats automatically. Each user can have one active hold or one confirmed booking. A hold lasts five minutes from assignment.

## Components and data

A Python booking service uses the standard library’s `sqlite3` module. SQLite stores one row per seat for the event, with a seat ID, state (`available`, `held`, or `confirmed`), user ID, hold ID, and expiry timestamp. The service uses its own clock for opening and expiry checks.

## Booking flows

- **Hold.** Reject requests before opening. Return an existing active hold with its original deadline, or return an existing confirmed booking. Otherwise, assign an available seat and record a new five-minute deadline. If all seats are held or booked, report that no seat is currently available. At the exact expiry time, a held seat becomes available for reassignment.
- **Confirm.** `confirm(user_id, hold_id)` matches the user and hold ID, then confirms only while the hold is active. It returns a `Booking` with the seat and hold IDs or `None` if the request fails. A repeat confirmation for the same successful hold returns the existing booking even after the original deadline. Matching the hold ID prevents a delayed request from confirming a newer hold.
- **Check status.** `check_status(user_id)` returns the caller’s active `Hold` with its deadline, their confirmed `Booking`, or `None` if the caller has no active hold or booking.

Hold and confirmation each use a single SQLite write transaction for their checks and updates. A confirmed seat stays booked after the original hold deadline. Serializing these updates guards against assigning two seats to one user or selling the same seat twice.

## Trade-off and verification

The least certain decision was whether to use SQLite for the first prototype. A dictionary in memory would have been quicker for the single-user case. SQLite lets reservations survive a restart and keeps eligibility and seat assignment in one write transaction.

The tests cover opening, seat assignment, expiry and reassignment, inventory limits, repeat initialization, and clock sampling inside the hold transaction. They also cover confirmation at the expiry boundary, ownership and hold ID checks, retries, and status lookup. Concurrent tests send 18 hold requests from six users for three seats, then confirm the winning holds with concurrent retries. They check every response and the final SQLite rows. Run the tests with `python3 -m unittest`.

I used AI to review the booking rules, draft the retry test plan, implement confirmation and status, and add the concurrency tests. All 19 tests passed on Python 3.14.5 across 20 consecutive runs.
