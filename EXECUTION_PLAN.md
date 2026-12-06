# Seat booking execution plan

Complete Phases 1 and 2 in about an hour for the take-home. Each phase fits one focused session and ends with a result you can hand off. The stretch phases have separate time budgets. [Design](DESIGN.md) · [Assignment and project context](project_context.md)

## Session dependencies

**START** is ready now. **SEQUENTIAL** waits for the listed phase to finish. **PARALLEL** can run alongside the listed sessions once its own dependency is met. Times are estimates.

| Phase | Session | Budget | Flag | Depends on |
| --- | --- | --- | --- | --- |
| 1 | Build and test the seat hold | 35 min | **START** | — |
| 2 | Verify and publish the take-home | 20–25 min | **SEQUENTIAL** | 1 |
| 3 | Reclaim expired holds | 20–25 min | **PARALLEL** with 2 or 6 | 1 |
| 4 | Implement confirmation and status | 30–35 min | **SEQUENTIAL** | 3 |
| 5 | Verify concurrent holds and bookings | 25–30 min | **SEQUENTIAL** | 4 |
| 6 | Write the 10× crowd note | 10–15 min | **PARALLEL** with 3, 4, or 5 | 2 |

The required path is **1 → 2**. If you run the optional code path **3 → 4 → 5** alongside Phase 2, branch from the green Phase 1 commit. Verify and publish the Phase 2 branch independently so the submission reflects what you tested. Phase 6 can use a separate branch or worktree and edit only the README scaling section. Run the suite after merging parallel changes.

## TDD and Vitest

Use strict test-driven development with Python’s standard-library `unittest`. Keep the red → green → refactor loop from your other project. Vitest is a JavaScript and TypeScript runner. Revisit it if a future frontend adds JavaScript or TypeScript behavior to test. The Python suite can exercise SQLite directly with just the standard library. [Python unittest documentation](https://docs.python.org/3/library/unittest.html) · [Vitest guide](https://vitest.dev/guide/)

1. Write one test for the next observable behavior and run it. Check that it fails for the intended reason. Add only the minimal interface stub if needed to reach the assertion.
2. Implement the smallest change that passes the test. Run the focused test and then `python3 -m unittest`.
3. Refactor with the suite green. End each coding session at a green checkpoint. Start with a controllable service clock and a temporary SQLite database so the tests can advance time without sleeping and exercise real transactions.

## Phase 1 — Build and test the seat hold

Use the Python function as the entry point. Work through one test at a time in this order.

1. **Assign a seat.** At opening, `hold(user_id)` returns a seat ID, a hold ID, and a deadline exactly five minutes after assignment. Use the event date and time zone to define 10:00, seed the event’s 500 seat rows, and make initialization safe to repeat.
2. **Preserve a hold on retry.** Advance the clock while the hold is active. The same user gets the same seat, hold ID, and original deadline. Put the eligibility check, selection, and update in one SQLite write transaction. Use `BEGIN IMMEDIATE` to acquire the write transaction before reading eligibility and sample the service clock once after acquiring it. [SQLite transaction documentation](https://www.sqlite.org/lang_transaction.html)
3. **Enforce opening time.** A request just before 10:00 returns a closed result and consumes zero seats. The assignment test covers exactly 10:00.
4. **Return an explicit full result.** Exhaust a small test inventory and verify the next user receives the no-seat result. A hold counts as active only while `expires_at > now`. Reclaiming its seat is Phase 3.

**Done when** the suite discovers and passes the assignment and retry tests through `python3 -m unittest`. If time runs short, keep that working slice green and carry any unfinished opening or capacity behavior into the submission notes.

## Phase 2 — Verify and publish the take-home

1. Add a short README that documents `python3 -m unittest` as the one-command verification path. Run it from a clean checkout and record the result and any unfinished behavior in `DESIGN.md`.
2. Keep `DESIGN.md` around one page. Check that it covers components, stored data, and both hold and confirmation flows. Record the decision that proved least certain and the alternative you considered. The current design identifies SQLite versus an in-memory store. Update the AI verification note with the actual result.
3. Review the files and Git history for secrets, employer code, and generated database or cache files. Publish the submission in a public Git repository and verify that an unauthenticated reader can open it.

**Done when** the public repository is reachable and the documented command runs the passing prototype tests. Submit the green slice at the time limit and record where you stopped.

## Phase 3 — Reclaim expired holds

With one seat and a controllable clock, prove a second user cannot claim the seat just before the deadline and can claim it exactly at the deadline. Then prove the original user can request another hold after expiry and receives a new hold ID and deadline when a seat is available. Reassign the expired seat in the same write transaction as the eligibility check.

**Done when** the expiry boundary and same-user retry tests pass and the seat is reusable on demand.

## Phase 4 — Implement confirmation and status

Use `confirm(user_id, hold_id)` from `DESIGN.md` so a delayed request cannot confirm a newer hold. Add individual tests for successful confirmation before expiry, rejection at expiry, wrong user or stale hold ID, repeat confirmation returning the original booking, and `hold` returning an existing confirmed booking. Keep confirmation checks and updates in one SQLite write transaction. Then add `check_status(user_id)` tests for an active hold with its deadline, a confirmed booking, and an empty result for absent or expired holds.

**Done when** both operations pass their tests and a confirmed seat stays booked after the original deadline.

## Phase 5 — Verify concurrent holds and bookings

Start a bounded burst of overlapping requests with repeated user IDs and more distinct users than seats. Give workers separate connections to one temporary SQLite file and use a fixed service clock. Check both returned IDs and final rows. Then confirm the successful holds with concurrent retries and check that each user has at most one booking and each seat ID has at most one distinct successful booking. Treat a database lock error as a test failure so it stays distinguishable from a full event.

**Done when** the full suite passes across repeated runs and every worker returns the expected result within the test deadline.

## Phase 6 — Write the 10× crowd note

Add a few lines to the README on using a waiting room to cap how many users reach the booking service. SQLite still decides who gets each seat. The five-minute timer starts when the seat is assigned.

**Done when** the note explains where admission is controlled and when the hold clock starts.
