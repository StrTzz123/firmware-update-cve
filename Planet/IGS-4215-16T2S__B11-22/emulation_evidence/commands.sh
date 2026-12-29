#!/bin/bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-22/out/commands.sh web'
# Use "all" (default) to replay the harness, original rc, other attempts and diagnostic repeat.
set -euo pipefail
cd "$HOME/lab_runs/B11-22"
. out/env.sh
mode=${1:-all}
case "$mode" in all|web) ;; *) echo "usage: bash out/commands.sh [all|web]" >&2; exit 2;; esac
src="$O"
exec 9<"$BASE"
flock -n 9 || exit 1
no_vm() {
  local matches
  matches=$(pgrep -a qemu-system | grep -F "$W/" || :)
  if [[ -n "$matches" ]]; then echo "This project's QEMU is still running" >&2; return 1; fi
}
no_vm
mkdir "$W" # refuse to reuse or delete a pre-existing tree
cleanup() {
  local result=$?
  trap - EXIT
  cd "$BASE"
  if no_vm && [[ "$W" == "$BASE/_work" && ! -L "$W" ]]; then
    rm -rf -- "$W"
  else
    result=1
  fi
  (pgrep -a qemu-system || :) | awk '{print $1,$2}' >"$O/qemu.after"
  sha256sum -c "$src/sample.sha256" || result=1
  exit "$result"
}
O=$(mktemp -d "$src/replay-XXXXXXXX")
export O IOT_QEMU_MIPSEB="$O/probe-qemu.sh"
trap cleanup EXIT
mkdir -p "$W"/{tmp,cache,config}
echo "Run directory $O"
cp "$src"/{env.sh,unpack.sh,unpack_sq.sh,layout.sh,qshs_lzma.c,sample.sha256,probe.sh,probe-qemu.sh,summarize.py,first.sh,watch.sh,guest.go,pack.sh,runvm.py,native.sh,raw.sh,rc-observe.sh,collect.sh} "$O/"
(pgrep -a qemu-system || :) | awk '{print $1,$2}' >"$O/qemu.before"
bash "$O/unpack.sh" >"$O/unpack.log" 2>&1
trial() {
  local tag=$1
  no_vm
  mkdir -p "$O/$tag"
  cp "$src/$tag/"{first,watch}.sh "$O/"
  cp "$O/"{first,watch}.sh "$O/$tag/"
  bash "$O/pack.sh"
  if [[ "$tag" == check ]]; then bash "$O/rc-observe.sh"; fi
  python "$O/runvm.py" "$tag"
  no_vm
}
if [[ "$mode" == all ]]; then
  bash "$O/probe.sh"
  no_vm
  python "$O/summarize.py"
  trial rc
  trial boa
fi
trial boa2
bash "$O/collect.sh"
if [[ "$mode" == all ]]; then
  no_vm
  bash "$O/native.sh"
  no_vm
  bash "$O/raw.sh"
  no_vm
  trial check
fi
python - <<'PY'
import os,json,pathlib
o=pathlib.Path(os.environ["O"])
meta=json.loads((o/'boa2/vm.json').read_text())
assert meta["ready_marker"] and len(meta["requests"])==2
assert all(p['curl_exit']==0 and ' 200 ' in p['status'] for p in meta['requests'])
assert b'<title>Login</title>' in (o/'entry.txt').read_bytes()
assert (o/'probes.txt').read_bytes().partition(b'\r\n\r\n')[2]==pathlib.Path('_work/rootfs/sqfs/home/web/index.html').read_bytes()
print("Verified index body, login page and HTTP statuses.")
PY
