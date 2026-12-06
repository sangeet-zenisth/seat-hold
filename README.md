# Seat hold prototype

This Python and SQLite prototype assigns seats for a single event. Booking opens at 10:00 in the event’s configured time zone. The event starts with 500 seats, and each hold lasts five minutes. Retrying an active hold returns the same seat and deadline.

## Run the tests

From the repository root, run the following with Python 3.11 or newer and IANA time zone data available to Python (for example, through your operating system’s `tzdata` package).

```sh
python3 -m unittest
```

The tests use a temporary SQLite database and a controllable clock. See [DESIGN.md](DESIGN.md) for the intended booking flow and the current implementation scope.
