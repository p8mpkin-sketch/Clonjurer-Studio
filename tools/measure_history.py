"""Measure real SQLite history queries on synthetic rows without creating archives."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from models import Database


def measure(total=50000):
    with TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "index.db")
        rows = []
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for i in range(total):
            host = f"sample-{i % 1000}.example"
            stamp = (start + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
            rows.append(
                (
                    1,
                    1,
                    i // 100 + 1,
                    i + 1,
                    1 + i % 20,
                    "每日计划",
                    "https://" + host + "/",
                    host,
                    stamp,
                    str(i),
                    524288,
                    95,
                    "",
                    "0" * 64,
                    3,
                )
            )
        try:
            with db._conn:
                db._conn.executemany(
                    "INSERT INTO site_versions VALUES(NULL," + ",".join("?" * 15) + ")",
                    rows,
                )
            results = {}
            for name, filters in [
                ("all", {}),
                ("one_site", {"url": "https://sample-125.example/"}),
                ("schedule", {"schedule_id": 6}),
                ("date", {"start": "2026-01-03", "end": "2026-01-04"}),
                ("search", {"q": "sample-72"}),
            ]:
                times = []
                for i in range(11):
                    t = perf_counter()
                    data = db.site_versions(1, filters, 24, 0)
                    times.append(round((perf_counter() - t) * 1000, 2))
                results[name] = {"rows": data["total"], "ms": median(times)}
            print(json.dumps(results, indent=2))
        finally:
            db.close()


if __name__ == "__main__":
    measure()
