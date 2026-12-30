"""Cross-check published scorecards using the Python standard library, offline."""

import csv
import json
from pathlib import Path
from statistics import mean

DOCS = Path(__file__).resolve().parents[2] / "docs"


def read(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def by_id(rows):
    mapping = {row["id"]: row for row in rows}
    check(len(mapping) == len(rows) == 20, "Expected 20 distinct sites")
    return mapping


def digests(folder, kind):
    entries = by_id([r for r in read(folder, "artifacts") if r["kind"] == kind])
    return {site: r["sha256"] for site, r in entries.items()}


def verify(folder=DOCS / "engine-timing", earlier=DOCS / "engine-http"):
    for kind in ("source", "browsertrix"):
        check(digests(folder, kind) == digests(earlier, kind), f"Changed {kind} digest")
    comp = by_id(read(folder, "comparison"))
    builds = by_id(read(folder, "zip-integrity"))
    zips = digests(folder, "new")
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    for site, build in builds.items():
        check(
            build["identical"] == "True" and zips[site] == build["zip_sha256"],
            f"ZIP mismatch on {site}",
        )
    for source, tool, column, time_column, key in (
        (folder, "new", "new_http", "new_s", "new"),
        (folder, "browsertrix", "browsertrix", "browsertrix_s", "browsertrix"),
        (earlier, "new", "previous_http", "previous_s", "previous_http"),
    ):
        samples = [r for r in read(source, "replays") if r["tool"] == tool]
        check(len(samples) == 60, f"Missing {key} replays")
        for site, row in comp.items():
            group = [r for r in samples if r["id"] == site]
            check(
                sorted(r["round"] for r in group) == ["1", "2", "3"],
                f"Missing replay on {site}",
            )
            check(
                all(
                    r["url"] == row["url"] and r["seconds"] == row[time_column]
                    for r in group
                ),
                f"Input changed on {site}",
            )
            if key == "new":
                check(
                    all(r["zip_sha256"] == zips[site] for r in group),
                    f"Replay ZIP mismatch on {site}",
                )
            check(
                round(mean(float(r["score"]) for r in group), 4) == float(row[column]),
                f"Score mismatch on {site}",
            )
        totals = {
            "seconds": round(sum(float(r[time_column]) for r in comp.values()), 3),
            "score": round(mean(float(r["score"]) for r in samples), 4),
            "pass": sum(r["actions"].count("+") for r in samples),
            "exact": sum(r["match"].count("+") for r in samples),
            "checks": len(samples) * 2,
        }
        check(
            all(summary[key][name] == value for name, value in totals.items()),
            f"Totals differ for {key}",
        )
        print(key, totals)
    print("20 references, 20 comparator archives and 20 export records agree.")


if __name__ == "__main__":
    verify()
