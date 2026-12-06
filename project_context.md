# Seat booking project context

## Assignment

An event opens 500 seats to a large crowd at 10:00. Each person can book one seat. A hold lasts five minutes and becomes a booking if confirmed before it expires. The take-home is scoped to about an hour.

### Required submission

- Write `DESIGN.md`, about one page, describing the main components, stored data, and hold and confirmation flows. A rough diagram is optional.
- Implement a seat hold for a single user and verify it with at least one test.
- Explain the decision we were least sure about and what we would have done instead.
- Provide a one-command run path and publish the submission in a public Git repository free of secrets and employer code. If time runs out, submit the working portion and say where we stopped.

### Optional stretches

- Test a burst of concurrent requests and verify that each user gets at most one seat and each seat is sold at most once.
- Implement hold expiry.
- Add a few lines on what changes with ten times the crowd.

## Booking rules

- Booking opens at 10:00. Before then, the service rejects new holds. The event date and time zone can be configuration if the prototype needs an opening-time check.
- The service assigns an available seat automatically. People have no seat picker.
- Each user can have at most one active hold or one confirmed booking for the event. After confirming, the user cannot book a second seat. After expiry, the user may try again.
- An active hold starts when the service assigns a seat. Repeating the request returns the same seat and keeps the original deadline.

## Service and data

Sketch one booking service with three operations. These names are Python functions in the simplest prototype and can be exposed as HTTP endpoints later.

| Operation | Expected behavior |
| --- | --- |
| `hold(user_id)` | Return the user's active hold or confirmed booking if one exists. Otherwise, assign an available seat and set its expiry to five minutes from now. Return an explicit result if no seat is available. |
| `confirm(user_id)` | Confirm the current hold before its deadline. A repeat after successful confirmation returns the same booking. For an HTTP implementation, include the hold ID returned by `hold` so a delayed request cannot confirm a newer hold. |
| `check_status(user_id)` | Report the caller's active hold and deadline, confirmed booking, or neither. This is useful if we add an API or UI. |

The design can store one row per seat with a seat ID, the current user's ID, a hold ID, an expiry timestamp, and a state such as available, held, or confirmed. Use server time for opening and expiry checks. In SQLite, perform the eligibility check and assignment in one write transaction. Confirmation also checks the owner and deadline in its transaction. This is the part to exercise under concurrency if we do the stretch.

### Expiry and availability

A hold is active while `expires_at > now`. Every availability read and allocation checks that deadline. If a hold expires at 10:05:37, the seat counts as available starting at 10:05:37, even if its row still contains the old hold. Another user can claim it immediately by replacing the expired hold in the allocation transaction. A late confirmation for the old hold fails. Confirmed bookings stay booked.

A once-a-minute cron job is optional cleanup. The correctness of allocation, availability, and confirmation comes from checking the deadline during each operation.

### UI and identity

The prototype can call `hold` directly with a test user ID. A webpage and a login system are outside the core scope. If we later expose the service publicly, derive the user ID from the signed-in session and let users see or confirm only their own bookings. A public availability view can show an aggregate seat count without revealing who holds any seat. A seat map adds little here because the service assigns seats automatically.

## Minimal implementation plan

1. Use Python and SQLite locally. Python includes `sqlite3`, so the prototype needs no separate database server. An in-memory Python store remains the simplest alternative if SQLite adds too much time.
2. Implement `hold` and test that it assigns a seat, records a five-minute deadline, and returns the same hold on retry. A controllable clock makes the test deterministic. Enforcing expiry on allocation and confirmation is stretch work for the prototype.
3. Write `DESIGN.md` for the full flow and record the trade-off. SQLite versus an in-memory store is a candidate. SQLite lets us exercise transactions and persists bookings across restarts. An in-memory store keeps the single-user prototype smaller. Record the decision that actually proved uncertain once we build it.
4. Run and document `python3 -m unittest`. Review the files before publishing the public repository.

### If we add an HTTP API

Run one local server for all endpoints. With Python's built-in `http.server` and `sqlite3`, `python3 app.py` can initialize the database and start the server on `http://localhost:8000`. Keep the test command independent of the server and test the same `hold` function the API calls. The public repository shares the code, and the prototype can run entirely on a laptop.

### If the crowd is ten times larger

Consider a waiting room that caps how many users reach the booking service at once. The database still decides who gets a seat. Time in the waiting room does not count toward the five-minute hold. A queue is optional in the design and unnecessary for the core prototype.
