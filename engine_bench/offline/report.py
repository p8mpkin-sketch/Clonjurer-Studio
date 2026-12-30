"""Check the run matrix and report speed independently from replay outcomes."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import median

from capture import TOOLS
from cases import CASES, DYNAMIC, STATIC

SIZES = ["wide", "narrow"]


def validate(rows, rounds, cases, tools=TOOLS):
    counts = Counter((r["case"], r["tool"], r["rep"]) for r in rows)
    expected = Counter(
        (n, t, str(i + 1)) for n in cases for t in tools for i in range(rounds)
    )
    if counts != expected:
        raise ValueError(
            f"Incomplete matrix or duplicates: expected {len(expected)} rows, got {len(rows)}."
        )
    for r in rows:
        if float(r["seconds"]) <= 0:
            raise ValueError("Invalid elapsed time")
        if r["status"] != "ok":
            continue
        for size in SIZES:
            if not 0 <= float(r[size + "_pct"]) <= 100:
                raise ValueError("Invalid pixel percentage")
            valid = ("00", "01", "10", "11") if r["case"] in DYNAMIC else ("",)
            if r[size + "_steps"] not in valid:
                raise ValueError("Invalid step status")


def stats(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    seconds = sum(float(r["seconds"]) for r in rows)

    def p50(column, cases):
        values = [float(r[column]) for r in ok if r["case"] in cases and r[column]]
        return f"{median(values):.3f}" if values else "-"

    def match(r, size):
        return float(r[size + "_pct"]) < 1

    def complete(r):
        return all(match(r, s) and "0" not in r[s + "_steps"] for s in SIZES)

    views = [sum(match(r, size) for r in ok) for size in SIZES]
    steps = sum(r[s + "_steps"].count("1") for r in ok for s in SIZES)
    attempts = 4 * sum(r["case"] in DYNAMIC for r in rows)
    qualified = sum(complete(r) for r in ok)
    return [
        f"{len(ok)}/{len(rows)}",
        p50("seconds", CASES),
        p50("seconds", STATIC),
        p50("seconds", DYNAMIC),
        f"{seconds:.2f}",
        f"{views[0]}/{len(rows)}",
        f"{views[1]}/{len(rows)}",
        f"{steps}/{attempts}" if attempts else "–",
        f"{qualified}/{len(rows)}",
        f"{60 * qualified / seconds:.2f}",
        str(sum(int(r["bytes"]) for r in ok)),
        p50("dom_s", DYNAMIC),
        p50("serialize_s", DYNAMIC),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "file", nargs="?", type=Path, default=Path(__file__).with_name("results.csv")
    )
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--tools", nargs="+", choices=TOOLS, default=TOOLS)
    parser.add_argument(
        "--history",
        action="store_true",
        help="Show history ZIP results for Clonjurer, using the same export times.",
    )
    args = parser.parse_args()
    with args.file.open(newline="") as f:
        rows = list(csv.DictReader(f))
    validate(rows, args.rounds, args.cases, args.tools)
    tools = args.tools
    if args.history:
        tools = [name for name in args.tools if name in ("clonjurer", "verified")]
        for row in rows:
            if row["tool"] in tools:
                for size in SIZES:
                    for suffix in ("_pct", "_steps"):
                        row[size + suffix] = row["history_" + size + suffix]
        validate(rows, args.rounds, args.cases, args.tools)
    for name in ["all"] + (args.cases if args.detail else []):
        print(
            name,
            "exports p50_s static_s js_s total_s wide narrow steps pass pass/min bytes js_dom_s js_serialize_s",
        )
        for tool in tools:
            selected = [
                r
                for r in rows
                if r["tool"] == tool and (name == "all" or r["case"] == name)
            ]
            print(tool, *stats(selected))


if __name__ == "__main__":
    main()
