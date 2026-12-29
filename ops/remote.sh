#!/usr/bin/env bash
# Usage: ./remote.sh user@host [site ./export.zip [port]]
set -euo pipefail
target=${1:?Pass user@host}
mode=${2:-platform}
base=/opt/clonjurer-offline-v2
[[ "$target" =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 2
cd "$(dirname "$0")"
sshport=${SSH_PORT:-22}
[[ $sshport =~ ^[0-9]+$ ]] || exit 2
mux=$(mktemp -d)
trap 'if [[ -S $mux/ctl ]]; then ssh -p "$sshport" -S "$mux/ctl" -O exit "$target" 2>/dev/null || true; fi; rmdir "$mux" 2>/dev/null || true' EXIT
cmd=(ssh -o ControlMaster=auto -o ControlPath="$mux/ctl" -o ControlPersist=30 -p "$sshport" -o StrictHostKeyChecking=yes -o ConnectTimeout=12 -o ServerAliveInterval=20)
if [[ -n "${SSH_PASSWORD_FILE:-}" ]]; then
  [[ "$SSH_PASSWORD_FILE" == /* ]] || SSH_PASSWORD_FILE="$OLDPWD/$SSH_PASSWORD_FILE"
  [[ -r $SSH_PASSWORD_FILE ]] || exit 2
  cmd=(sshpass -f "$SSH_PASSWORD_FILE" "${cmd[@]}" -o NumberOfPasswordPrompts=1 -o PubkeyAuthentication=no)
fi
remote(){ "${cmd[@]}" "$target" "$@"; }
send(){
  local file=$1 name=$2 hash=$3
  if remote "cd $base && test -f $name && echo '$hash  $name' | sha256sum --check --status"; then return; fi
  echo "Uploading $name"
  "${cmd[@]}" "$target" "cd $base && umask 077 && cat > $name.part && echo '$hash  $name.part' | sha256sum --check --status && mv $name.part $name" <"$file"
}
sum(){ if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1; }
remote "set -e; test \$(uname -m) = x86_64; docker version --format '{{.Server.Version}}'; umask 077; mkdir -p $base"
id=$(cat runtime.id)
[[ $id =~ ^sha256:[0-9a-f]{64}$ ]] || exit 2
if [[ $(remote "docker image inspect --format '{{.Id}}' clonjurer-studio-runtime:2 2>/dev/null || true") != "$id" ]]; then
  send runtime.tar.gz runtime.tar.gz "$(sum runtime.tar.gz)"
fi
for f in platform.tar.gz platform.sha256 runtime.sha256 runtime.id install.sh; do send "$f" "$f" "$(sum "$f")"; done
case "$mode" in
  platform) remote "cd $base && time bash install.sh platform";;
  site)
    file=${3:?Pass a prototype ZIP}; [[ $file == /* ]] || file="$OLDPWD/$file"
    port=${4:-18999}; [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] || exit 2
    hash=$(sum "$file"); [[ $hash =~ ^[0-9a-f]{64}$ ]] || exit 2
    send "$file" "upload-$hash.zip" "$hash"
    remote "cd $base && time bash install.sh site upload-$hash.zip $port";;
  *) exit 2;;
esac
