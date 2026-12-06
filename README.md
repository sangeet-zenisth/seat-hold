# Seat booking prototype

This Python and SQLite prototype assigns seats for a single event. Booking opens at 10:00 in the event’s configured time zone. The event starts with 500 seats, and each hold lasts five minutes. Users can confirm an active hold and check the status of their hold or booking. Retrying an active hold returns the same seat and deadline.

## Run the tests

From the repository root, run the following with Python 3.11 or newer and IANA time zone data available to Python (for example, through your operating system’s `tzdata` package).

```sh
python3 -m unittest
```

The tests use a temporary SQLite database and a controllable clock. See [DESIGN.md](DESIGN.md) for the booking flow and service return values.
