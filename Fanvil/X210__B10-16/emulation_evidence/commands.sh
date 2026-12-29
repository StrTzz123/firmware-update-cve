#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-16/out/commands.sh [all|post|layout]'
# 复现实验。结果另存到 out/replay-*，不覆盖首次采集。
# 首次直接在 ~/lab_runs/B10-16 操作，R=$HOME/lab_runs/B10-16/_work/vol/4294967295/rootfs
# (cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-16/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json ~/lab_runs/B10-16/out/boot.json > ~/lab_runs/B10-16/out/boot.log 2>&1)
# 首轮运行中另开 ssh 查看本任务 pgrep -a qemu-system 的映射并执行过
# curl -q --noproxy '*' -sS -i --max-time 6 -H 'Host: 192.168.0.1' http://127.0.0.1:39407/ > out/harness-curl.txt 2>&1
# 复跑不要复用旧端口。capture_harness.py 在自动关闭前按本轮动态端口采集。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-16"
D=$PWD
mode=${1:-all}
case "$mode" in all|post|layout) ;; *) echo 'usage: commands.sh [all|post|layout]' >&2; exit 2 ;; esac
sha256sum -c out/sample.sha256
if pgrep -a qemu-system | grep -F "$D/" ; then exit 1; fi
# mkdir without -p ensures an existing _work is never removed or reused.
mkdir "$D/_work"
cd "$D/_work"
B=$PWD; W="$B/_work"; O=$B/out; P=$HOME/.conda/envs/iotverify/bin/python
mkdir "$O"
finish() {
  rc=$?
  trap - EXIT
  set +e
  cd "$D" || exit 1
  (pgrep -a qemu-system || true) | cut -d' ' -f1,2 > "$O/qemu.after"
  if pgrep -a qemu-system | grep -F "$B/"; then
    echo "VM still running, retaining $B" >&2; exit 1
  fi
  dst="$D/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
  mv -- "$O" "$dst" || exit 1
  [ "$B" = "$D/_work" ] && rm -rf -- "$B"
  echo "$dst"
  exit "$rc"
}
trap finish EXIT
ln -s "$D/sample.fw" sample.fw
cp "$D/emu_boot_probe.py" .
cp "$D/out"/{restore.py,pack.py,lab-init,lab-capture,run_vm.py,capture_harness.py,check.py} out/
mkdir -p "$W/tmp" "$W/cache" "$W/config"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1 HISTFILE=/dev/null
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTMPDIR="$TMPDIR" GOMAXPROCS=4 GOENV=off GOPROXY=off GOSUMDB=off
R="$W/vol/4294967295/rootfs"
(pgrep -a qemu-system || true) | cut -d' ' -f1,2 > out/qemu.before
sha256sum sample.fw > out/sample.sha256
cat emu_boot_probe.py > out/emu_boot_probe.source.txt
binwalk sample.fw > out/binwalk.txt 2>&1
"$P" - <<'PY'
from pathlib import Path
b=Path('sample.fw').read_bytes()
assert b[0x294310:0x294314]==b'UBI#' and len(b)==41370384
Path('_work/zImage').write_bytes(b[0x100:0x294310])
Path('_work/root.ubi').write_bytes(b[0x294310:])
PY
7z l _work/root.ubi > out/7z.log 2>&1 || true
ubireader_display_info _work/root.ubi > out/ubi.txt 2>&1
ubireader_extract_files -o _work/unpack _work/root.ubi > out/unpack.log 2>&1
"$P" "$O/restore.py" "$R" > out/restore.log 2>&1
cat out/restore.log | head -16
ls -l "$R"/bin/busybox "$R"/etc/init.d/rcS "$R"/usr/bin/XGUI

(
date -u; cat out/sample.sha256; file -L sample.fw _work/zImage _work/root.ubi
cat out/binwalk.txt out/ubi.txt out/devices.json
"$P" - <<'PY'
import zlib,re
from pathlib import Path
b=Path("sample.fw").read_bytes()
print(re.findall(rb'[ -~]{7,}',b[:256]))
print(re.findall(b'Linux version [^\\0]+',zlib.decompress(b[18047:],31))[:1])
PY
cd "$R"
for f in bin/busybox sbin/init usr/sbin/httpd usr/bin/XGUI usr/bin/post bin/upgrade-flash webroot/cgi-bin/webconfig webroot/cgi-bin/ota-upgrade-cgi; do
  echo "=== $f ==="; file "$f"; file -L "$f"; readelf -h "$f" || true
done
echo '=== UBIFS extracted tree (host modes, no device nodes) ==='
LC_ALL=C find . -printf '%M %10s  %p %l\n' | LC_ALL=C sort -k3
for f in userdata.tar.gz resource.tar.gz; do echo "=== contents of $f ==="; tar tzf "$f"; done
) > out/layout.txt 2>&1
wc -l out/layout.txt
"$P" - <<'PY' > out/kernel-info.txt
import struct, re, zlib
from pathlib import Path
b=Path("sample.fw").read_bytes()
k=zlib.decompress(b[18047:],31)
print('ARM zImage magic, start, end:', *(hex(v) for v in struct.unpack_from("<III",b,0x124)))
print('UBI at 0x294310, %d blocks' % ((len(b)-0x294310)//131072))
print('Selected embedded kernel strings:')
for s in re.findall(rb'[ -~]{6,}',k):
 if re.search(rb'Linux version |BCM911188|BCM11188|BCMRING|[Uu]nrecognized/unsupported machine|^Machine: |^Broadcom |^console=tty|root=ubi',s):
  print(s.decode()[:260])
PY
( cd "$R"; printf '\n=== product ===\n'; cat etc/product
printf '\n=== inittab ===\n'; cat etc/inittab
printf '\n=== init script excerpts ===\n'
grep -nE 'postdetect|httpd |XGUI|192.168.1.179|ifconfig lo|mtdblock|mount -t ubifs|_NOT_ mounted' etc/init.d/{udev,network,onephone_apps,nvdata,userdata}
printf '\n=== webroot/index.html ===\n'; cat webroot/index.html
printf '\n=== references in static HTML, no form submitted ===\n'
grep -nEi 'frame .*src=|<form .*action=' webroot/html/{top,ota,upgrade}.html
) > out/startup.txt
{
 date -u
 uname -srmo
 qemu-system-arm --version
 "$P" --version
 "$P" -c "import importlib.metadata as m;print('ubi-reader',m.version('ubi-reader'))" || true
 git -C "$HOME/IotAgentQemu" rev-parse HEAD || true
 sha256sum emu_boot_probe.py "$HOME"/datasets/kernels/arm_virt/{vmlinuz-6.1.0-50-armmp,modules/{virtio_mmio,failover,net_failover,virtio_net}.ko} _work/zImage _work/root.ubi
 ( cd "$R"; for t in f l d; do echo "$t $(find . -type "$t" -print | wc -l)"; done )
} > out/environment.txt 2>&1

if [ "$mode" = layout ]; then sha256sum -c out/sample.sha256; exit 0; fi
if [ "$mode" = all ]; then
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTMPDIR="$TMPDIR" GOMAXPROCS=4 GOENV=off GOPROXY=off GOSUMDB=off
(
 cd "$HOME/IotAgentQemu"
 rc=0
 "$HOME/.conda/envs/iotverify/bin/python" "$HOME/lab_runs/B10-16/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
 echo "$rc" > "$O/boot.exit"
)
cat out/boot.log | tail -55
if pgrep -a qemu-system | grep -F "$W/" ; then exit 1; fi
qemu-system-arm -machine help > "$O/machines.txt"
qemu-system-arm --version > "$O/qemu-version.txt"
rc=0
timeout --verbose -k 3 10 qemu-system-arm -name B10-16-original -accel tcg -M virt,highmem=off -cpu cortex-a15 -m 512M -smp 1 -no-user-config -nodefaults -no-reboot -monitor none -display none -serial stdio -nic none -kernel "$W/zImage" -append 'console=ttyAMA0,115200 earlyprintk debug ignore_loglevel panic=-1' </dev/null >out/original-console.log 2>out/original-stderr.log || rc=$?
echo "$rc" > out/original.exit
wc -c out/original-*.log; head -c 1000 out/original-*.log; cat out/original.exit
"$P" out/pack.py base && mkdir -p out/base && { rc=0; "$P" out/run_vm.py base > out/base/run.log 2>&1 || rc=$?; echo "$rc" > out/base/run.exit; tail -30 out/base/run.log; tail -4 out/base/qemu.stderr; }
"$P" out/pack.py ram && mkdir -p out/ram && { rc=0; "$P" out/run_vm.py ram > out/ram/run.log 2>&1 || rc=$?; echo "$rc" > out/ram/run.exit; tail -30 out/ram/run.log; tail -4 out/ram/qemu.stderr; }
fi
"$P" out/pack.py post && mkdir -p out/post && { rc=0; "$P" out/run_vm.py post > out/post/run.log 2>&1 || rc=$?; echo "$rc" > out/post/run.exit; tail -30 out/post/run.log; tail -4 out/post/qemu.stderr; }
if [ "$mode" = all ]; then
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
mkdir -p out/harness
(
 cd "$HOME/IotAgentQemu"
 rc=0
 "$P" "$O/capture_harness.py" --rootfs "$R" --probe "GET /" --json "$O/harness/boot.json" > "$O/harness/boot.log" 2>&1 || rc=$?
 echo "$rc" > "$O/harness/boot.exit"
)
tail -36 out/harness/boot.log
fi
for x in console.log netstat.txt probes.txt; do cp "out/post/$x" "out/$x"; done
"$P" out/check.py > out/verification.txt 2>&1
cat out/verification.txt
sha256sum -c out/sample.sha256 > out/sample-check.txt
