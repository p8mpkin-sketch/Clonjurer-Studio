"""Seven further cold starts of the same animation ZIP. No network, no score replacement."""

import sys
from pathlib import Path
from statistics import mean

from compare_report import record, write_csv
from delivered_http import play
from http_report import read, sha


def repeat(base):
    job = base / "new/17"
    expected = sha(job / "site.zip")
    rows = []
    for i in range(1, 8):
        trial = base / f"motion-repeat-{i}"
        play(base, "new", 17, trial)
        dest = trial / "new/17"
        stats = read(dest / "result.json")
        if stats.get("digest") != expected:
            raise ValueError("Different project bundle")
        result = record(base, "new", 17, root=trial)
        rows.append(
            dict(
                restart=i,
                **result,
                zip_sha256=expected,
                fold_sha256=sha(dest / "fold.png"),
            )
        )
    write_csv(base / "motion-repeat.csv", rows)
    print(
        "mean",
        round(mean(r["score"] for r in rows), 4),
        "exact",
        sum(r["exact"] for r in rows),
    )


if __name__ == "__main__":
    repeat(Path(sys.argv[1]).resolve())
