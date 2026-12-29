"""Get the Linux config digest from a Docker save archive, including containerd exports."""

import json
from pathlib import Path
import re
import sys
import tarfile

with tarfile.open(sys.argv[1], "r|gz") as archive:
    for entry in archive:
        if entry.name == "manifest.json":
            records = json.load(archive.extractfile(entry))
            if len(records) != 1:
                raise ValueError("Expected one image")
            digest = Path(records[0]["Config"]).stem
            if not re.fullmatch("[a-f0-9]{64}", digest):
                raise ValueError("Invalid config digest")
            print("sha256:" + digest)
            break
    else:
        raise ValueError("Unknown docker save format")
