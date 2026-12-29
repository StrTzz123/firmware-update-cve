#!/bin/bash
# From the workstation: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-19/out/commands.sh'
# Replay to a fresh subdirectory to keep the observed outputs unchanged.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B05-19
src=$PWD
exec 9<"$src/out/commands.sh"
flock -n 9 || { echo "B05-19 replay already running" >&2; exit 2; }
if pgrep -a qemu-system | grep -F "$src/"; then echo 'Existing B05-19 VM' >&2; exit 2; fi
sha256sum -c out/sample.sha256
B=$(mktemp -d "$src/out/replay.XXXXXXXX")
export B
echo "Recording replay in $B/out"
cd "$B"
mkdir out
ln -s "$src/sample.fw" sample.fw
ln -s "$src/emu_boot_probe.py" emu_boot_probe.py
cp "$src"/out/{deps.sh,build.sh,guest-init.sh,guest-compat.sh,compat.sh,run-vm.py,pty.c,pty.sh,pty2.sh,gettrace.sh,trace.sh,summarize.py} out/
export TMPDIR=$B/_work/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$B/_work/cache
cleanup() {
  cd "$B"
  if pgrep -a qemu-system | grep -F "$B/"; then
    echo "Check listed B05-19 VM before cleanup" >&2
    return 1
  fi
  rm -rf -- "$B/_work"
  sha256sum -c out/sample.sha256 >out/integrity.txt
  pgrep -a qemu-system | awk '{print $1,$2,($0~/lab_runs\/B05-19\//?"B05-19":"other")}' >out/qemu-after.txt || true
  date -u >out/end-utc.txt
}
trap cleanup EXIT
mkdir _work
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" _work/home
date -u > out/start-utc.txt
sha256sum sample.fw > out/sample.sha256
pgrep -a qemu-system | awk '{print $1,$2,($0~/lab_runs\/B05-19\//?"B05-19":"other")}' > out/qemu-before.txt || true
unzip -o sample.fw -d _work/zip >out/unpack.log
pkg=(_work/zip/*/update.pkg)
{
  cat out/sample.sha256
  file -L sample.fw
  unzip -l sample.fw
  file "$pkg"
  sha256sum "$pkg"
  od -Ax -tx1z -N 160 "$pkg"
  HOME="$B/_work/home" binwalk "$pkg" 
} > out/layout.txt 2>&1
pkg=(_work/zip/*/update.pkg)
unzip -o "$pkg" -d _work/rootfs >>out/unpack.log 2>&1
ipc=_work/rootfs/mnt/mtd/ipc
{
 unzip -Z -l "$pkg"
 unzip -l "$ipc/config_default.zip"
 find _work/rootfs -type f -exec file {} +
 for f in "$ipc"/* "$ipc"/update/* "$ipc"/p2psys/*; do
   if [ -f "$f" ] && file -b "$f" | grep -q '^ELF'; then
     echo "== $f =="
     readelf -h "$f"
     readelf -l "$f" | grep -i interpreter || true
     readelf -d "$f" | grep NEEDED || true
     readelf -A "$f"
   fi
 done
} >>out/layout.txt 2>&1
rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python "$B"/emu_boot_probe.py --rootfs "$B/_work/rootfs" --probe "GET /" --json "$B"/out/boot.json > "$B"/out/boot.log 2>&1 ) || rc=$?
echo "$rc" >out/boot.rc
if [ ! -s out/boot.json ] && python -m json.tool out/boot.log >/dev/null; then cp out/boot.log out/boot.json; fi
ipc=_work/rootfs/mnt/mtd/ipc
for name in ipc_server onvif; do
  unzip -o "$ipc/$name" -d "$ipc/tmpfs" >>out/unpack.log 2>&1
  chmod u+x "$ipc/tmpfs/$name"
  {
    unzip -l "$ipc/$name"
    file "$ipc/tmpfs/$name"
    sha256sum "$ipc/tmpfs/$name"
    readelf -h -l -A -d "$ipc/tmpfs/$name"
  } >>out/layout.txt 2>&1
done
bash out/deps.sh >out/packages.log 2>&1
sha256sum -c "$src/out/packages.sha256" >> out/packages.log
bash out/build.sh >out/build.log 2>&1
python out/run-vm.py vendor labmode=vendor
for variant in compat pty pty2; do
  bash "out/$variant.sh" >"out/$variant-build.log" 2>&1
  python out/run-vm.py "$variant" "labmode=$variant"
done
bash out/gettrace.sh >out/gettrace.log 2>&1
grep '  _work/strace.deb$' "$src/out/gettrace.log" | sha256sum -c -
bash out/trace.sh >out/trace-build.log 2>&1
python out/run-vm.py trace labmode=trace
python out/summarize.py >out/verification.txt

