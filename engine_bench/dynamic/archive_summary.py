"""Build paired metrics and a fail-closed acceptance check using measured results only."""

import argparse
import csv
import json
import shutil
from pathlib import Path
from statistics import mean, median

from compare_report import SITES, write_csv
from compare_view import build


def read(path):
    with path.open() as fp:
        return list(csv.DictReader(fp))


def summary(base, target):
    for key in ("detail", "catalog", "zoom", "repeat-playback"):
        shutil.copyfile(base / f"{key}.csv", target / f"{key}.csv")
    rows = read(target / "repeat-playback.csv")
    raw = read(target / "measurements.csv")
    if len(rows) != len(SITES) * 6 or len(raw) != len(SITES) * 11:
        raise ValueError("Incomplete matrix")
    pairs = []
    results = {}
    keys = ["new", "browsertrix"]
    for tool in keys:
        total = [r for r in raw if r["tool"] == tool]
        for r in total:
            trial = [x for x in rows if x["id"] == r["id"] and x["tool"] == tool]
            trial.sort(key=lambda s: int(s["repetition"]))
            if [t["repetition"] for t in trial] != ["1", "2", "3"] or not all(
                t["score"] and t["pass_count"] for t in trial
            ):
                raise ValueError("Missing replay")
            if any(
                trial[0][k] != r[k] for k in ["score", "pass_count", "match", "seconds"]
            ):
                raise ValueError("Initial replay mismatch")
            r["mean"] = round(mean(float(t["score"]) for t in trial), 4)
            r["responses"] = sum(int(t["pass_count"]) for t in trial)
            r["matches"] = sum(int(t["exact"]) for t in trial)
        secs = [float(t["seconds"]) for t in total]
        results[tool] = {
            "seconds": round(sum(secs), 3),
            "median": round(median(secs), 3),
            "score": round(mean(float(t["score"]) for t in total), 3),
            "actions": sum(int(t["pass_count"]) for t in total),
            "exact": sum(int(t["exact"]) for t in total),
            "mean_score": round(mean(t["mean"] for t in total), 3),
            "responses": sum(t["responses"] for t in total),
            "matches": sum(t["matches"] for t in total),
        }
    for n, site in SITES.items():
        a, b = [
            next(r for r in raw if r["tool"] == tool and r["id"] == str(n))
            for tool in keys
        ]
        pairs.append(
            {
                "id": n,
                "category": site["category"],
                "url": site["url"],
                "new_seconds": a["seconds"],
                "browsertrix_seconds": b["seconds"],
                "speedup": round(float(b["seconds"]) / float(a["seconds"]), 2),
                "new_score": a["score"],
                "browsertrix_score": b["score"],
                "new_mean": a["mean"],
                "browsertrix_mean": b["mean"],
                "mean_diff": round(a["mean"] - b["mean"], 3),
                "new_actions_6": a["responses"],
                "browsertrix_actions_6": b["responses"],
                "new_exact_6": a["matches"],
                "browsertrix_exact_6": b["matches"],
            }
        )
    write_csv(target / "paired.csv", pairs)
    for key in ("speedup", "mean_diff"):
        cutoff = 1 if key == "speedup" else 0
        results[key] = {
            "win": sum(p[key] > cutoff for p in pairs),
            "tie": sum(p[key] == cutoff for p in pairs),
            "loss": sum(p[key] < cutoff for p in pairs),
        }
    a, b = results["new"], results["browsertrix"]
    zoom = [r for r in read(target / "zoom.csv") if r["tool"] == "new"]
    results["acceptance"] = {
        "speed": a["seconds"] < b["seconds"] and a["median"] < b["median"],
        "first_score": a["score"] > b["score"],
        "repeat_score": a["mean_score"] > b["mean_score"],
        "responses": a["responses"] == 120,
        "state_match": a["matches"] >= b["matches"],
        "zoom": len(zoom) == 7 and all(r["passed"] == "True" for r in zoom),
    }
    report = json.dumps(results, indent=2)
    (target / "summary.json").write_text(report + "\n")
    print(report)
    build(target)
    if not all(results["acceptance"].values()):
        raise SystemExit("One or more aggregate checks failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("base", type=Path)
    p.add_argument("target", type=Path)
    a = p.parse_args()
    summary(a.base, a.target)
