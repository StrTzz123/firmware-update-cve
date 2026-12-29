#!/usr/bin/env bash
# On the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-02/out/commands.sh'
# With --all the two intermediate guest variants are repeated as well.
# --extract stops after unpacking and inventory. --manual runs only the final guest after extraction.
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-02"
base=$PWD
src=$base/out
mode=default
if (( $# )); then mode=$1; fi
case "$mode" in default|--all|--extract|--manual) ;; *) echo "Usage: $0 [--all|--extract|--manual]" >&2; exit 2;; esac
sha256sum -c "$src/sample.before.sha256"
# Use a private, fresh run directory. Archive results separately to preserve the original evidence.
mkdir "$base/_work"
cd "$base/_work"
stage=$PWD
result=$(mktemp -d "$src/replay-XXXXXXXX")
mkdir -p out _work/tmp _work/cache _work/config
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$stage/_work/tmp XDG_CACHE_HOME=$stage/_work/cache XDG_CONFIG_HOME=$stage/_work/config
check_vm() {
  local lines
  lines=$(pgrep -a qemu-system || true)
  if printf '%s\n' "$lines" | grep -F "$base/_work/"; then
    echo "A B02-02 VM is still running" >&2
    return 1
  fi
}
finish_run() {
  local rc=$?
  trap - EXIT
  cd "$base"
  if ! check_vm; then echo "Live guest detected, keeping $stage for diagnosis." >&2; exit 1; fi
  sha256sum -c "$src/sample.before.sha256" > "$stage/out/sample.check" || rc=1
  mv "$stage/out" "$result/logs"
  rm -rf -- "$base/_work"
  echo "Saved $result/logs"
  exit "$rc"
}
trap finish_run EXIT
check_vm
ln -s "$base/sample.fw" sample.fw
cp "$src"/{unpack.sh,layout.sh,read_sq.py,profile.py,probe.sh,arm-isolated,build.py,run.py,test-cert.sh,start,observe,verify.py} out/
# Redirect only replay output paths. Keep the original emu_boot_probe.py and harness read-only.
sed -i -e 's|^B=.*|B=$PWD|' -e 's|~/lab_runs/B02-02/out/|$B/out/|g' out/probe.sh
sed -i "s|^base=Path.home().*|base=Path.cwd()|" out/profile.py
bash out/unpack.sh >out/unpack.log 2>&1
bash out/layout.sh
if [[ "$mode" == --extract ]]; then exit 0; fi
if [[ "$mode" != --manual ]]; then
  bash out/probe.sh
  check_vm
  python out/profile.py
fi
if [[ "$mode" == --all ]]; then
  for variant in vendor dhcp; do
    mkdir -p "out/$variant"
    cp "$src/$variant"/{build.py,run.py,start,observe} "out/$variant/"
    sed -i "s|P('out/'+name)|P(__file__).with_name(name)|" "out/$variant/build.py"
    if [[ "$variant" == dhcp ]]; then bash out/test-cert.sh >out/dhcp/cert.log 2>&1; fi
    python "out/$variant/build.py" >"out/$variant/build.log" 2>&1
    python "out/$variant/run.py" "$variant" >"out/$variant/runner.log" 2>&1
    check_vm
  done
fi
bash out/test-cert.sh >out/cert.log 2>&1
python out/build.py >out/build.log 2>&1
python out/run.py >out/runner.log 2>&1
check_vm
cat out/run.json
python out/verify.py >out/verify.txt
cat out/verify.txt
