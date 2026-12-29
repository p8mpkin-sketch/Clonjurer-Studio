#!/usr/bin/env bash
# Offline installer for a private platform or a read-only website prototype.
set -Eeuo pipefail
invocation=$PWD
cd "$(dirname "$0")"
root=$(pwd -P)
mode=${1:-platform}
image=clonjurer-studio-runtime:2
fail(){ echo "$*" >&2; exit 1; }
port(){ [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] && (( $1 <= 65535 )) || fail "Invalid port"; }
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || fail 'This bundle requires Linux amd64'
docker version --format '{{.Server.Version}}' >/dev/null
exec 9>.install.lock
flock -n 9 || fail 'Another install is in progress'
sha256sum --quiet -c platform.sha256
expected=$(cat runtime.id)
[[ "$expected" =~ ^sha256:[0-9a-f]{64}$ ]] || fail 'Invalid image digest'
actual=$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)
# containerd-based engines report an OCI index ID. Cache the mapping only after
# checking the config in their own docker save output against the signed-off ID.
if [[ "$actual" != "$expected" && ( -z "$actual" || "$(cat .runtime-map 2>/dev/null || true)" != "$expected $actual" ) ]]; then
  sha256sum -c runtime.sha256
  docker load -i runtime.tar.gz
  actual=$(docker image inspect --format '{{.Id}}' "$image")
  if [[ "$actual" != "$expected" ]]; then
    docker save "$image" | tar -xOf - manifest.json | grep -F "${expected#sha256:}" >/dev/null || fail 'Image verification failed'
    echo "$expected $actual" > .runtime-map
  fi
else
  echo 'Runtime already installed. No package downloads.'
fi
revision=$(cut -d' ' -f1 platform.sha256)
release="$root/releases/$revision"
mkdir -p "$root/releases"
if [[ ! -d "$release" ]]; then
  stage=$(mktemp -d "$root/releases/build.XXXXXX")
  tar -xzf platform.tar.gz --no-same-owner -C "$stage"
  chmod -R a+rX "$stage"
  mv "$stage" "$release"
fi
args=(--init --restart unless-stopped --security-opt no-new-privileges --cap-drop ALL
      --mount "type=bind,src=$release,dst=/opt/clonjurer,readonly"
      --log-opt max-size=8m --log-opt max-file=3)
case "$mode" in
  platform)
    name=clonjurer-studio
    main=${CLONER_PORT:-18997}; preview=${CLONER_PREVIEW_PORT:-18998}
    port "$main"; port "$preview"; [[ "$main" != "$preview" ]] || fail 'Ports must differ'
    args+=(-p "127.0.0.1:$main:$main" -p "127.0.0.1:$preview:$preview"
           -e CLONER_PORT="$main" -e CLONER_PREVIEW_PORT="$preview"
           -e CLONER_SESSION_COOKIE=clonjurer_remote -e CLONER_CONTEXTS=2
           -e TZ="${TZ:-Asia/Singapore}" --shm-size=1g
           -v clonjurer-studio-data:/data)
    start=(python app.py)
    probe="http://127.0.0.1:$main/healthz"
    ;;
  site)
    main=${3:-18999}; port "$main"
    name=clonjurer-site-$main
    file=${2:?Pass a generated prototype.zip}
    [[ "$file" == /* ]] || file="$invocation/$file"
    [[ -f "$file" ]] || fail 'Missing site archive'
    digest=$(sha256sum "$file"|cut -d' ' -f1)
    mkdir -p sites
    if [[ ! -f "sites/$digest.zip" ]] || ! echo "$digest  sites/$digest.zip" | sha256sum --check --status; then
      install -m 644 "$file" "sites/$digest.zip.tmp"
      mv "sites/$digest.zip.tmp" "sites/$digest.zip"
    fi
    args+=(-p "127.0.0.1:$main:8000" --read-only --tmpfs /tmp:size=64m --memory=512m
           --mount "type=bind,src=$root/sites/$digest.zip,dst=/site.zip,readonly")
    start=(python -m core.prototype)
    probe="http://127.0.0.1:$main/__healthz"
    ;;
  *) fail 'Use platform or site <zip> [port]' ;;
esac
spec=$(printf '%s\n' "$expected" "$revision" "${digest:-}" "${args[@]}" "${start[@]}" | sha256sum | cut -d' ' -f1)
ready(){ curl -fsS --max-time 2 "$probe" 2>/dev/null | grep -Eq '"ok":[[:space:]]*true'; }
old=""
if docker inspect --type container "$name" >/dev/null 2>&1; then
  [[ $(docker inspect -f '{{index .Config.Labels "clonjurer.owned"}}' "$name") == yes ]] || fail "Unmanaged container $name"
  if [[ $(docker inspect -f '{{index .Config.Labels "clonjurer.spec"}}' "$name") == "$spec" ]] && ready; then
    echo "$name already healthy at $probe"
    exit 0
  fi
  old="$name-rollback-$(date +%s)"
  docker rename "$name" "$old"
  if ! docker stop --time 45 "$old" >/dev/null; then
    docker rename "$old" "$name"
    fail 'Unable to stop the previous release'
  fi
fi
rollback(){
  echo 'Health check failed. Restoring previous service.' >&2
  if [[ $(docker inspect -f '{{index .Config.Labels "clonjurer.spec"}}' "$name" 2>/dev/null || true) == "$spec" ]]; then
    docker rm -f "$name" >/dev/null
  fi
  if [[ -n "$old" ]]; then docker rename "$old" "$name"; docker start "$name" >/dev/null; fi
}
trap rollback ERR
docker run -d --pull=never --name "$name" --label clonjurer.owned=yes --label clonjurer.spec="$spec" "${args[@]}" "$image" "${start[@]}" >/dev/null
for n in $(seq 1 150); do
  if [[ $(docker inspect -f '{{.State.Running}}' "$name") == true ]] && ready; then
    trap - ERR
    if [[ -n "$old" ]]; then docker rm "$old" >/dev/null; fi
    echo "$name healthy at $probe"
    exit 0
  fi
  sleep 0.3
done
rollback
exit 1
