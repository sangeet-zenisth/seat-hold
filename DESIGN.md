# Seat booking design

At 10:00 in the event’s configured time zone, booking opens for 500 seats. The service assigns seats automatically. Each user can have one active hold or one confirmed booking. A hold lasts five minutes from assignment.

## Components and data

A Python booking service uses the standard library’s `sqlite3` module. SQLite stores one row per seat for the event, with a seat ID, state (`available`, `held`, or `confirmed`), user ID, hold ID, and expiry timestamp. The service uses its own clock for opening and expiry checks.

## Intended booking flows

- **Hold.** Reject requests before opening. Return an existing active hold with its original deadline, or return an existing confirmed booking. Otherwise, assign an available seat and record a new five-minute deadline. If all seats are held or booked, report that no seat is currently available. At the exact expiry time, a held seat becomes available for reassignment.
- **Confirm.** Match the user and hold ID, then confirm only while the hold is active. A repeat confirmation for the same successful hold returns the existing booking. Including the hold ID prevents a delayed request from confirming a newer hold.
- **Check status.** Return the caller’s active hold with its deadline, their confirmed booking, or an empty result.

The hold implementation performs its checks and assignment in a single SQLite write transaction. Confirmation will use the same transaction boundary to check the owner and deadline before updating the seat. Serializing these updates guards against assigning two seats to one user or selling the same seat twice.

## Trade-off and verification

The least certain decision was whether to use SQLite for the first prototype. A dictionary in memory would have been quicker for the single-user case. SQLite lets reservations survive a restart and keeps eligibility and seat assignment in one write transaction.

The submitted prototype implements `hold(user_id)`. Its tests cover the opening boundary, seat assignment, the five-minute deadline, retries, full inventory, repeat initialization, and clock sampling inside the write transaction. Run them with `python3 -m unittest`.

Expired holds stop being returned at their deadline, but their seats stay occupied in the prototype. Reclaiming those seats, confirming holds, looking up booking status, and testing concurrent requests are future work.

I used AI to review the booking rules, draft the retry test plan, and verify the test suite. All seven tests passed on Python 3.14.5.
