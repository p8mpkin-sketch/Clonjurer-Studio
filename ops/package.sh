#!/usr/bin/env bash
# No user databases, credentials, caches or private workspace content enter the bundle.
set -euo pipefail
cd "$(dirname "$0")/.."
out="$PWD/dist/clonjurer-amd64"
mkdir -p "$out"
image=clonjurer-studio-runtime:2
hash_file(){
  if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi
}
if [[ ${1:-} != --code-only ]]; then
  docker build --platform linux/amd64 --target runtime -t "$image" .
  docker run --platform linux/amd64 --rm --network none "$image" python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(); print(b.version); b.close(); p.stop()'
  docker save "$image" | gzip -1 > "$out/runtime.tar.gz"
  python3 ops/runtime_id.py "$out/runtime.tar.gz" > "$out/runtime.id"
  (cd "$out" && hash_file runtime.tar.gz > runtime.sha256)
fi
test -s "$out/runtime.id"
test -s "$out/runtime.tar.gz"
cp ops/install.sh ops/remote.sh "$out/"
cp docs/DEPLOYMENT.md "$out/README.md"
python3 ops/build_platform.py "$out"
if [[ ${1:-} != --code-only || ${2:-} == --bundle ]]; then
  files=()
  for file in install.sh remote.sh runtime.id runtime.tar.gz runtime.sha256 platform.tar.gz platform.sha256 README.md; do
    files+=("clonjurer-amd64/$file")
  done
  COPYFILE_DISABLE=1 tar -cf dist/clonjurer-linux-amd64.tar -C dist "${files[@]}"
  (cd dist && hash_file clonjurer-linux-amd64.tar > clonjurer-linux-amd64.tar.sha256)
fi
