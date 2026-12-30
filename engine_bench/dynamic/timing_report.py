"""Publish the last full set of exports, with evidence for every earlier attempt."""

import csv
import json
import shutil
import sys
from pathlib import Path

from http_publish import publish

PREVIOUS = Path(__file__).resolve().parents[2] / "docs" / "engine-http"


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    with path.open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load(path):
    return json.loads(path.read_text())


def index(path):
    return {r["id"]: r for r in read(path / "comparison.csv")}


def identities(path):
    return {
        (r["id"], r["kind"]): r["sha256"]
        for r in read(path / "artifacts.csv")
        if r["kind"] in {"source", "browsertrix"}
    }


def verify(path, previous):
    ref = identities(PREVIOUS)
    if len(ref) != 40 or identities(path / "report") != ref:
        raise ValueError(f"Reference mismatch in {path}")
    rows = index(path / "report")
    if set(rows) != set(previous) or len(rows) != 20:
        raise ValueError("Incomplete site list")
    builds = read(path / "zip-integrity.csv")
    if len(builds) != 20 or not all(r["identical"] == "True" for r in builds):
        raise ValueError("ZIP integrity failed")
    hashes = {r["id"]: r["zip_sha256"] for r in builds}
    plays = read(path / "report/replays.csv")
    obtained = [
        (r["id"], r["round"])
        for r in plays
        if r["tool"] == "new" and r["zip_sha256"] == hashes[r["id"]]
    ]
    if sorted(obtained) != sorted((n, str(i)) for n in rows for i in range(1, 4)):
        raise ValueError("Incomplete or unmatched replays")
    for site, r in rows.items():
        if any(
            r[key] != previous[site][key]
            for key in ("url", "browsertrix", "browsertrix_s")
        ):
            raise ValueError("Different comparator")
    return rows


def report(out, trials):
    previous = index(PREVIOUS)
    out.mkdir(parents=True, exist_ok=True)
    attempts = []
    timings = []
    all_rows = []
    for path in trials:
        rows = verify(path, previous)
        stats = load(path / "report/summary.json")
        run = stats["new"]
        totals = {
            k: run[k]
            for k in (
                "seconds",
                "score",
                "paired",
                "pass",
                "exact",
                "checks",
                "page_errors",
            )
        }
        attempts.append(
            {
                "sample": path.name,
                **totals,
                "below98": sum(float(row["new_http"]) < 98 for row in rows.values()),
                "fallback": sum(r["metric"] == "fallback" for r in rows.values()),
            }
        )
        for n, r in rows.items():
            old = previous[n]
            r.update(
                previous_http=old["new_http"],
                previous_paired=old["new_paired"],
                previous_s=old["new_s"],
                delta_http=round(float(r["new_http"]) - float(old["new_http"]), 4),
                focus_six=float(old["new_http"]) < 98,
            )
            job = path / "new" / n
            phases = load(job / "phases.json")
            timings.append(
                {
                    "sample": path.name,
                    "id": n,
                    "site": r["category"],
                    "seconds": r["new_s"],
                    "archive_first": phases.get("archive_first", False),
                    "build_probe": phases.get("interactive_score", ""),
                    "bytes": (job / "site.zip").stat().st_size,
                }
            )
            all_rows.append({"sample": path.name, **r})
    # The final *complete* run is the report even if an earlier score was higher.
    latest = trials[-1]
    for file in ("replays.csv", "artifacts.csv"):
        shutil.copyfile(latest / "report" / file, out / file)
    for stem in (
        "zoom",
        "detail",
        "catalog",
        "gallery",
        "external",
        "zip-integrity",
        "motion",
    ):
        shutil.copyfile(latest / (stem + ".csv"), out / (stem + ".csv"))
    if (latest / "motion-repeat.csv").exists():
        extra = read(latest / "motion-repeat.csv")
        digest = next(
            r["zip_sha256"]
            for r in read(latest / "zip-integrity.csv")
            if r["id"] == "17"
        )
        if len(extra) != 7 or any(
            r["zip_sha256"] != digest or r["id"] != "17" for r in extra
        ):
            raise ValueError("Unmatched Vite stability trial")
        write(out / "motion-repeat.csv", extra)
    stats["focus_ge98"] = sum(
        r["focus_six"] and float(r["new_http"]) >= 98 for r in rows.values()
    )
    stats["previous_http"] = load(PREVIOUS / "summary.json")["new"]
    stats["sample"] = latest.name
    (out / "summary.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n"
    )
    write(out / "comparison.csv", list(rows.values()))
    write(out / "iterations.csv", attempts)
    write(out / "timings.csv", timings)
    write(out / "trials.csv", all_rows)
    publish(out)
    print(attempts[-1])


if __name__ == "__main__":
    report(Path(sys.argv[1]), [Path(x) for x in sys.argv[2:]])
