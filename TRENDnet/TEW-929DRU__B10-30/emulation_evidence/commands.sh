#!/usr/bin/env bash
# 从客户端复现: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-30/out/commands.sh'
# 附加 --history 可顺序重跑原厂内核、两次早期诊断和最终实验。默认只重做探测和最终实验。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-30"
export B="$PWD" W="$PWD/_work"
src=$PWD/out
case "${1:-}" in ''|--history) ;; *) echo 'Usage: commands.sh [--history]' >&2; exit 2;; esac
sha256sum -c "$src/sample.sha256"
if pgrep -a qemu-system | grep -F ' -name B10-30-'; then echo 'B10-30 VM already running' >&2; exit 1; fi
mkdir "$W" || { echo 'Existing _work left untouched' >&2; exit 1; }
O=$(mktemp -d "$src/replay-XXXXXXXX")
export O
echo "Logs in $O"
vm=; label=
stop_run() {
 if [ -n "$vm" ]; then
  touch "$W/stop-$label"
  wait "$vm" || :
  vm=
 fi
}
clean_run() {
 trap - EXIT HUP INT TERM
 stop_run
 if pgrep -a qemu-system | grep -F ' -name B10-30-' > "$O/qemu-after.txt"; then
   echo 'Check B10-30 processes' >&2
   exit 1
 fi
 echo "No B10-30 QEMU process matched" >> "$O/qemu-after.txt"
 rm -rf -- "$W"
 sha256sum -c "$O/sample.sha256" | tee "$O/integrity-after.txt"
}
trap clean_run EXIT
trap 'exit 1' HUP INT TERM
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
export XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data
mkdir "$TMPDIR" "$XDG_CACHE_HOME"
cp "$src/"{*.sh,*.py,network,insmod.S,sample.sha256,debian.sha256} "$O/"
bash "$O/environment.sh"
bash "$O/unpack.sh"
bash "$O/layout.sh"
cp "$W/rootfs/etc/openwrt_release" "$O/openwrt_release"
bash "$O/probe.sh"
cat "$O/boot.log"
bash "$O/kernel.sh" > "$O/kernel.log" 2>&1
cmp -s "$O/debian.sha256" "$W/debian.sha256" || echo 'Mirror changed since original run, see kernel.log' >&2
start_run() {
 label=$1
 bash "$O/build.sh" "$label"
 bash "$O/run-vm.sh" "$label" &
 vm=$!
}
wait_web() {
 local log="$O/$label/observe.log"
 for n in $(seq 1 160); do
   kill -0 "$vm" 2>/dev/null || return 1
   if [ -f "$log" ] && grep -aFq 'procd: - init complete -' "$log" && grep -aEq '192\.168\.10\.1:443 +.*LISTEN.*/uhttpd' "$log" && grep -aEq '192\.168\.10\.1:80 +.*LISTEN.*/uhttpd' "$log"; then
    sleep 3
    return 0
   fi
   sleep 1
 done
 echo 'Timed out waiting for init complete and LAN listeners, trying GET anyway' >&2
}
if [ "${1:-}" = --history ]; then
 bash "$O/vendor.sh"
 start_run system
 sleep 37
 bash "$O/http.sh" system first luci
 sleep 8
 bash "$O/http.sh" system second luci
 sleep 13
 bash "$O/http.sh" system third luci
 stop_run
 start_run full
 sleep 68
 bash "$O/http.sh" full initial luci
 wait_web
 bash "$O/http.sh" full late luci
 stop_run
 python "$O/index.py" full
 python "$O/milestones.py" "$O/full"
else
 python "$O/vendor.py"
fi
bash "$O/restore.sh"
start_run verified
wait_web
bash "$O/http.sh" verified web luci
python "$O/check-page.py"
sleep 14
bash "$O/http.sh" verified repeat luci
stop_run
python "$O/index.py" verified
python "$O/milestones.py" "$O/verified"
bash "$O/publish-logs.sh"
