"""Inspect the contents and behaviour of a trusted exported local project."""

import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from catalog_trace import catalog, compare, digest
from delivered_http import local_check, project, sync_playwright
from detail_checks import check, inspect_page


def detail(base, n):
    job = base / "new" / str(n)
    with (
        sync_playwright() as pw,
        pw.chromium.launch() as browser,
        project(job) as (url, _),
    ):
        return local_check(
            browser, url, job, n, inspect_page=catalog if n == 11 else inspect_page
        )


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve()
    with ThreadPoolExecutor(max_workers=3) as pool:
        source = pool.submit(compare, base, "source")
        replay = pool.submit(compare, base, "browsertrix")
        jobs = {n: pool.submit(detail, base, n) for n in (5, 11, 12)}
        other = {n: pool.submit(check, base, ("browsertrix", n)) for n in (5, 12)}
        groups = {
            "source": source.result(),
            "download": jobs[11].result(),
            "browsertrix": replay.result(),
        }
    with (base / "detail.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["tool", "id", "initial", "after", "restored_or_moved", "passed"]
        )
        for n in (5, 12):
            writer.writerow(["download", n, *jobs[n].result()])
            writer.writerow(other[n].result())
    with (base / "catalog.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "tool",
                "step",
                "count",
                "ordered_digest",
                "sorted_digest",
                "same_multiset",
            ]
        )
        for t, steps in groups.items():
            for i, names in enumerate(steps):
                writer.writerow(
                    [
                        t,
                        ("initial", "react", "clear")[i],
                        len(names),
                        digest(names),
                        digest(sorted(names)),
                        sorted(names) == sorted(groups["source"][i]),
                    ]
                )
