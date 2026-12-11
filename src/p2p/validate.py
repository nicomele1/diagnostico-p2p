"""Validation of the converted event log against the official dataset description.

Official figures (BPI Challenge 2019 description, 4TU.ResearchData / figshare):
251,734 cases, 1,595,923 events, 42 activities, 627 users (607 human, 20 batch) and
76,349 purchase documents.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from p2p.extract import CASES_PATH, EVENTS_PATH

OFFICIAL = {
    "cases": 251_734,
    "events": 1_595_923,
    "activities": 42,
    "human_users": 607,
    "batch_users": 20,
    "documents": 76_349,
}

# Earliest plausible event date. Anything before it (1948, 1993, ...) is a mistyped vendor
# document date; see docs/decisions.md.
MIN_PLAUSIBLE_TS = "2017-01-01"
# Vendor-entered activities: their timestamps are document dates typed by the vendor.
VENDOR_ACTIVITIES = ("Vendor creates invoice", "Vendor creates debit memo")


@dataclass(frozen=True)
class Check:
    name: str
    expected: object
    actual: object

    @property
    def ok(self) -> bool:
        return self.expected == self.actual


def connect(events: Path = EVENTS_PATH, cases: Path = CASES_PATH) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with ``events`` and ``cases`` views over the parquet files (UTC)."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"CREATE VIEW events AS SELECT * FROM read_parquet('{events}')")
    con.execute(f"CREATE VIEW cases AS SELECT * FROM read_parquet('{cases}')")
    return con


def profile(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Counts used by the checks."""
    row = con.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM cases),
            (SELECT COUNT(*) FROM events),
            (SELECT COUNT(DISTINCT case_id) FROM events),
            (SELECT COUNT(DISTINCT activity) FROM events),
            (SELECT COUNT(DISTINCT "user") FROM events WHERE "user" LIKE 'user\\_%' ESCAPE '\\'),
            (SELECT COUNT(DISTINCT "user") FROM events WHERE "user" LIKE 'batch\\_%' ESCAPE '\\'),
            (SELECT COUNT(DISTINCT purchasing_document) FROM cases),
            (SELECT COUNT(*) FROM events WHERE timestamp IS NULL)
        """
    ).fetchone()
    keys = (
        "cases",
        "events",
        "cases_with_events",
        "activities",
        "human_users",
        "batch_users",
        "documents",
        "null_timestamps",
    )
    return dict(zip(keys, row, strict=True))


def out_of_order_events(con: duckdb.DuckDBPyConnection) -> int:
    """Events whose timestamp is earlier than the previous event of the same case."""
    return con.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT timestamp < LAG(timestamp) OVER (PARTITION BY case_id ORDER BY event_index)
                AS earlier
            FROM events
        ) WHERE earlier
        """
    ).fetchone()[0]


def anomalous_timestamps(con: duckdb.DuckDBPyConnection) -> int:
    """Events before 2017 or after the last timestamp recorded by the system itself."""
    return con.execute(
        f"""
        WITH bounds AS (
            SELECT MAX(timestamp) AS last_system_ts FROM events
            WHERE activity NOT IN {VENDOR_ACTIVITIES}
        )
        SELECT COUNT(*) FROM events, bounds
        WHERE timestamp < TIMESTAMPTZ '{MIN_PLAUSIBLE_TS}' OR timestamp > last_system_ts
        """
    ).fetchone()[0]


def run_checks(con: duckdb.DuckDBPyConnection, official: bool = True) -> list[Check]:
    """Structural checks always; counts against the official description if ``official``."""
    p = profile(con)
    checks = [
        Check("every case has events", p["cases"], p["cases_with_events"]),
        Check("no null timestamps", 0, p["null_timestamps"]),
        Check("events ordered within each case", 0, out_of_order_events(con)),
    ]
    if official:
        checks += [Check(f"{k} = official", v, p[k]) for k, v in OFFICIAL.items()]
    return checks


def main() -> None:
    con = connect()
    checks = run_checks(con)
    for c in checks:
        print(f"[{'OK' if c.ok else 'FAIL'}] {c.name}: expected {c.expected}, got {c.actual}")
    print(f"[info] anomalous timestamps: {anomalous_timestamps(con)} events")
    if not all(c.ok for c in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
