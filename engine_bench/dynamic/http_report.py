"""Report all cold captures and replays without dropping unavailable rows."""

import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path
from statistics import mean, median

from compare_live import ROOT
from compare_report import SITES, read, record, write_csv

sys.path.insert(0, str(ROOT))
from core.clone.support import compute_visual_similarity

ARCHIVE = ROOT / "docs/engine-archive"


def avg(values):
    return round(mean(values), 4)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def similarity(left, right):
    return compute_visual_similarity(left, right)["score"]


def collect(base, tool, folder, n, r):
    job = folder / tool / str(n)
    result = read(job / "result.json")
    row = record(base, tool, n, root=folder)
    if row["score"] == "":
        raise ValueError(f"Incomplete case {job}")
    shot = job / "fold.png"
    paired = ""
    quality = read(job / "quality.json")
    if tool != "browsertrix":
        ws = base / tool / str(n) / "state/workspaces/1"
        original = ws / (
            "http_source.png"
            if (ws / "http_source.png").exists()
            else "original_preview.png"
        )
        paired = similarity(original, shot)
        if not quality or result.get("digest") != sha(
            base / tool / str(n) / "site.zip"
        ):
            raise ValueError(f"Artifact mismatch {job}")
    second = row["score"]
    if r > 1:
        control = base / f"control{r}/source" / str(n)
        if (
            len([s for s in read(control / "checks.json").get("steps", []) if s["ok"]])
            != 2
        ):
            raise ValueError(f"Invalid control {control}")
        second = similarity(control / "fold.png", shot)
    return {
        **row,
        "round": r,
        "paired_score": paired,
        "independent_repeat": second,
        "startup_s": result.get("startup", ""),
        "page_errors": quality.get("errors", ""),
        "module_failure": quality.get("module_failure", ""),
        "screenshot_sha256": sha(shot),
        "zip_sha256": result.get("digest", ""),
    }


def aggregate(rows):
    times = [r["seconds"] for r in rows if r["round"] == 1]
    startup = [r["startup_s"] for r in rows if r["startup_s"] != ""]
    paired = [r["paired_score"] for r in rows if r["paired_score"] != ""]
    by_round = sorted({r["round"] for r in rows})
    return {
        "sites": len(times),
        "seconds": round(sum(times), 3),
        "median_s": median(times),
        "score": avg(r["score"] for r in rows),
        "paired": avg(paired) if paired else None,
        "rounds": [
            avg(row["score"] for row in rows if row["round"] == i) for i in by_round
        ],
        "paired_rounds": [
            avg(row["paired_score"] for row in rows if row["round"] == i)
            for i in by_round
        ]
        if paired
        else None,
        "independent_repeat": avg(r["independent_repeat"] for r in rows),
        "pass": sum(r["pass_count"] for r in rows),
        "exact": sum(r["exact"] for r in rows),
        "checks": 2 * len(rows),
        "startup_median": median(startup) if startup else None,
        "page_errors": sum(int(r["page_errors"] or 0) for r in rows)
        if paired
        else None,
    }


def data(base, target):
    target.mkdir(parents=True, exist_ok=True)
    previous = {
        int(r["id"]): r
        for r in csv.DictReader((ARCHIVE / "measurements.csv").open())
        if r["tool"] == "before"
    }
    behind = {
        int(r["id"])
        for r in csv.DictReader((ARCHIVE / "paired.csv").open())
        if float(r["mean_diff"]) < 0
    }
    samples = {}
    for tool in ("prior", "new", "browsertrix"):
        rows = []
        for r in [1] if tool == "prior" else [1, 2, 3]:
            folder = base / f"round{r}"
            if tool == "prior":
                folder = base / "comparison"
            if tool == "browsertrix" and r == 1:
                folder = base
            rows.extend(collect(base, tool, folder, n, r) for n in SITES)
        samples[tool] = rows
        print(tool, aggregate(rows), flush=True)
    stats = {k: aggregate(v) for k, v in samples.items()}
    write_csv(
        target / "replays.csv",
        [sample for batch in samples.values() for sample in batch],
    )
    matrix = []
    evidence = []
    for n, site in SITES.items():
        chosen = {
            k: aggregate([r for r in v if r["id"] == n]) for k, v in samples.items()
        }
        p, a, b = (chosen[t] for t in ("prior", "new", "browsertrix"))
        source = base / "source" / str(n) / "fold.png"
        meta = read(base / "new" / str(n) / "phases.json")
        workspace = base / "new" / str(n) / "state/workspaces/1"
        captured = workspace / "http_source.png"
        if not captured.is_file():
            captured = workspace / "original_preview.png"
        for label, f in [
            ("new", base / f"new/{n}/site.zip"),
            ("prior", base / f"prior/{n}/site.zip"),
            (
                "browsertrix",
                base / f"browsertrix/{n}/data/collections/sample/sample.wacz",
            ),
            ("source", source),
            ("source_at_capture", captured),
        ]:
            evidence.append(
                {"id": n, "kind": label, "bytes": f.stat().st_size, "sha256": sha(f)}
            )
        matrix.append(
            {
                "id": n,
                "category": site["category"],
                "url": site["url"],
                "was_behind": n in behind,
                "old_http": float(previous[n]["score"]),
                "old_retested": p["score"],
                "old_paired": p["paired"],
                "new_http": a["score"],
                "new_first": a["rounds"][0],
                "new_paired": a["paired"],
                "browsertrix": b["score"],
                "gap": round(a["score"] - b["score"], 4),
                "old_s": p["seconds"],
                "new_s": a["seconds"],
                "browsertrix_s": b["seconds"],
                "startup_s": a["startup_median"],
                "new_actions": a["pass"],
                "new_exact": a["exact"],
                "browsertrix_actions": b["pass"],
                "browsertrix_exact": b["exact"],
                "page_errors": a["page_errors"],
                "new_other_sources": a["independent_repeat"],
                "browsertrix_other_sources": b["independent_repeat"],
                "source_at_capture": similarity(source, captured),
                "control_2": similarity(source, base / f"control2/source/{n}/fold.png"),
                "control_3": similarity(source, base / f"control3/source/{n}/fold.png"),
                "metric": meta.get("archive_probe", {}).get("metric", "fallback"),
            }
        )
    write_csv(target / "comparison.csv", matrix)
    write_csv(target / "artifacts.csv", evidence)
    stats["historical_http"] = avg(r["old_http"] for r in matrix)
    stats["source_at_capture"] = avg(r["source_at_capture"] for r in matrix)
    stats["paired_ge98"] = sum(r["new_paired"] >= 98 for r in matrix)
    stats["speed_wins"] = sum(r["new_s"] < r["browsertrix_s"] for r in matrix)
    stats["control"] = [
        avg(r[key] for r in matrix) for key in ("control_2", "control_3")
    ]
    for label, entries in [
        ("all", matrix),
        ("previous_10", [r for r in matrix if r["was_behind"]]),
    ]:
        stats[label] = {
            k: sum(fn(r["gap"]) for r in entries)
            for k, fn in [
                ("wins", lambda x: x > 0),
                ("ties", lambda x: x == 0),
                ("losses", lambda x: x < 0),
            ]
        }
        stats[label]["count_ge98"] = sum(r["new_http"] >= 98 for r in entries)
    stats["startup_max_s"] = max(r["startup_s"] for r in samples["new"])
    (target / "summary.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n"
    )
    for file in ("zoom.csv", "detail.csv", "catalog.csv"):
        if (base / file).exists():
            shutil.copyfile(base / file, target / file)
    return matrix, stats


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve()
    target = Path(sys.argv[2]).resolve()
    data(base, target)
