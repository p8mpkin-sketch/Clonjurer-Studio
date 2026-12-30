"""Check all delivered ZIP members against the frozen read-only project tree."""

import csv
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

from run import SITES


def inspect(job):
    """Read members without extracting or executing the packaged application."""
    source = job / "state/workspaces/1"
    project = source / "flask_app"
    expected = {
        "clone_site_1/" + p.relative_to(project).as_posix(): p
        for p in project.rglob("*")
        if p.is_file()
    }
    if (source / "offline-demo.zip").is_file():
        expected["offline-demo.zip"] = source / "offline-demo.zip"
    site = job / "site.zip"
    with site.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    total = 0
    with ZipFile(site) as archive:
        if not expected or sorted(expected) != sorted(archive.namelist()):
            raise ValueError(f"Missing, extra or duplicated members in {site}")
        for name, path in expected.items():
            size = 0
            with path.open("rb") as original, archive.open(name) as member:
                while True:
                    block = original.read(1 << 20)
                    if member.read(1 << 20) != block:
                        raise ValueError(f"Content mismatch in {site} for {name!r}")
                    if not block:
                        break
                    size += len(block)
            total += size
    return job.name, digest, len(expected), total, True


def audit(base):
    rows = [inspect(base / "new" / str(n)) for n in SITES]
    with (base / "zip-integrity.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "zip_sha256", "files", "unpacked_bytes", "identical"])
        writer.writerows(rows)
    print("Verified", len(rows), "archives and", sum(r[2] for r in rows), "members")


if __name__ == "__main__":
    audit(Path(sys.argv[1]).resolve())
