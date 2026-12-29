#!/usr/bin/env bash
# 在远端运行。如从本机调用，使用 ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-22/out/commands.sh'
# 首次实测结果在 out/。复现用独立目录，避免覆盖本次的 boot.json 和原始日志。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B06-22
export BASE="$PWD"
mode=${1:---all}
case "$mode" in --all|--verify|--layout) ;; *) echo 'Use --all, --verify or --layout' >&2; exit 2;; esac
sha256sum -c out/sample.sha256
test -d out && test ! -L out
if pgrep -a qemu-system | grep -F -e "$BASE/" -e ' -name B06-22-'; then echo "B06-22 already running" >&2; exit 1; fi
B06_RESULTS="$(mktemp -d "$BASE/out/replay-XXXXXXXX")"
export B06_RESULTS
R="$B06_RESULTS"
echo "Output: $R"
mkdir _work # refuse any pre-existing workspace
cleanup() {
  cd "$BASE"
  pgrep -a qemu-system | awk '{print $1,$2}' >"$R/qemu-after.txt" || :
  if pgrep -a qemu-system | grep -F -e "$BASE/" -e ' -name B06-22-' >"$R/qemu-remaining.txt"; then
    echo "A B06-22 process is still present. See $R/qemu-remaining.txt" >&2
    return 1
  fi
  rm -rf -- "$BASE/_work"
  sha256sum -c out/sample.sha256 | tee "$R/sample-after.txt"
}
trap cleanup EXIT
mkdir -p _work/tmp _work/cache _work/config
export BASE="$PWD" PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/cache" XDG_CONFIG_HOME="$PWD/_work/config" GOCACHE="$PWD/_work/gocache" GOTELEMETRY=off
export H="$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness"

pgrep -a qemu-system | awk '{print $1,$2}' >"$R/qemu-before.txt" || :
python emu_boot_probe.py --help >"$R/help.txt"
7z x -o_work sample.fw >"$R/unpack.log" 2>&1
fw=_work/Airlive_AC1200R_1.17_upg.bin
binwalk "$fw" >>"$R/unpack.log" 2>&1
# 首轮 unsquashfs 不支持 LZMA。保留诊断，并统一用 7z 提取。
unsquashfs -o 1114112 -ll "$fw" >"$R/unsquashfs.txt" 2>>"$R/unpack.log" || :
dd if="$fw" of=_work/fs.sqfs bs=65536 skip=17 status=none
7z l _work/fs.sqfs >"$R/squashfs.txt" 2>&1 || test "$?" -eq 1
truncate -s 4284416 _work/fs.sqfs
7z l -slt _work/fs.sqfs >"$R/modes.txt"
7z x -o_work/rootfs _work/fs.sqfs >>"$R/unpack.log" 2>&1
python out/restore_modes.py
python out/kernel_info.py >"$R/kernel-info.txt"
(
{
  sha256sum sample.fw _work/*.bin _work/fs.sqfs
  file sample.fw _work/*.bin _work/fs.sqfs
  head -n 25 "$B06_RESULTS/unpack.log"
  cat "$B06_RESULTS/kernel-info.txt"
  cd _work/rootfs
  cat ro/etc/version
  cat etc/inittab
  ls -l init sbin/init etc/init.d/rcS ro/etc/init.d/rcS usr/sbin/httpd bin/nvd
  for f in bin/busybox bin/easyedx sbin/lighttpd web/cgi-bin/*.cgi; do
    echo "=== $f ==="; file "$f"; readelf -h "$f"
  done
  echo "=== Rootfs list (7z mode metadata restored, dev/console will be 5,1 in guest) ==="
  find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  echo "=== 7z l ==="
  cat "$B06_RESULTS/squashfs.txt"
} >"$B06_RESULTS/layout.txt" 2>&1
)
if [[ "$mode" == --layout ]]; then exit 0; fi
if [[ "$mode" == --all ]]; then
  # 首次实测 --json ~/lab_runs/B06-22/out/boot.json > ~/lab_runs/B06-22/out/boot.log 2>&1
  # IOT_QEMU_MIPSEL 在相同的回环端口上运行 QEMU，并记录 ttyS0、限制来宾出站。
  export IOT_QEMU_MIPSEL="$BASE/out/probe-qemu.py" GOMAXPROCS=4 GOFLAGS="-p=4" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
  export GOMODCACHE="$BASE/_work/gomod" GOPATH="$BASE/_work/gopath" GOTOOLCHAIN=local
  (
    cd ~/IotAgentQemu || exit 1
    ~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-22/emu_boot_probe.py --rootfs "$BASE/_work/rootfs" --probe "GET /" --json "$R/boot.json" > "$R/boot.log" 2>&1
  ) && rc=0 || rc=$?
  echo "$rc" >"$R/boot.rc"
  cat "$R/boot.log"
  phases=(native vendor verify)
else
  phases=(verify)
fi
for phase in "${phases[@]}"; do
  mkdir "$R/$phase"
  cp "out/$phase/start" "out/$phase/observe" "$R/$phase/"
  cp "$R/$phase/start" "$R/$phase/observe" "$R/"
  python out/build.py
  python -u out/launch.py "$phase"
done
cp "$R"/verify/{console.log,dmesg.log,observer.log,netstat.txt,sockets.txt,ifconfig.txt,probes.txt,curl.stderr,curl.txt,repeat-probes.txt,repeat-curl.stderr,run.json,qemu.txt} "$R/"
cat "$R/netstat.txt"
head -n 7 "$R/probes.txt"
