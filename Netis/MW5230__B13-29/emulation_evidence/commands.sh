#!/usr/bin/env bash
# On the server: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-29/out/commands.sh'
# Replays go to out/replay.XXXXXXXX. The first run used out/ directly.
set -eu
umask 077
case ${1:-all} in
  all) modes=(native web verified factory bridged) ;;
  web) modes=(verified) ;;
  bridged) modes=(bridged) ;;
  *) echo 'Usage: commands.sh [all|web|bridged]' >&2; exit 2 ;;
esac
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B13-29"
RUN=$PWD
W=$RUN/_work
SRC=$RUN/out
[ ! -e "$W" ] && [ ! -L "$W" ] || { echo "_work exists, stop to preserve it" >&2; exit 2; }
sha256sum -c "$SRC/sample.sha256"
O=$(mktemp -d "$SRC/replay.XXXXXXXX")
echo "Saving to $O"
export B13_ROOT="$RUN"
mkdir "$W"
cleanup() {
  cd "$RUN"
  pgrep -a qemu-system > "$O/qemu.final.txt" || :
  if pgrep -a qemu-system | grep -F "$W/"; then
    echo "QEMU is still using _work, preserving it" >&2
    return 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$SRC/sample.sha256" | tee "$O/sample.after.txt"
}
trap cleanup EXIT
cp "$SRC"/{pack.py,init.sh,run.py,collect.py,audit.py} "$O/"
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONPYCACHEPREFIX=$W/pycache PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
export GOCACHE=$W/go-cache GOTMPDIR=$TMPDIR GOTELEMETRY=off GOPATH=$W/go GOENV=off GOTOOLCHAIN=local GOMAXPROCS=4
export CCACHE_DIR=$W/ccache XDG_DATA_HOME=$W/data XDG_STATE_HOME=$W/state
export LC_ALL=C
ulimit -c 0

sha256sum sample.fw > "$O/sample.sha256"
binwalk sample.fw > "$O/binwalk.txt" 2>&1
unsquashfs -s -o 1440866 sample.fw > "$O/superblock.txt"
rc=0
unsquashfs -no-progress -processors 2 -d "$W/rootfs" -o 1440866 sample.fw > "$O/unpack.log" 2>&1 || rc=$?
echo "$rc" > "$O/unpack.exit"
[ "$rc" = 0 ] || [ "$rc" = 2 ] || exit "$rc"
R=$W/rootfs
{
  cat "$O/sample.sha256" "$O/binwalk.txt" "$O/superblock.txt"
  printf '\n=== Executables and links in the extracted rootfs ===\n'
  (
    cd "$R"
    ls -l sbin/init bin/webs bin/sh bin/init.sh
    cat bin/webs
    for f in bin/busybox bin/boa bin/access_manager bin/cscripts bin/flash bin/cgitest.cgi web/cgi-bin/cgitest.cgi bin/update_main bin/checkupfile lib/ld-uClibc.so.0; do
      [ -f "$f" ] || continue
      printf '\n=== %s ===\n' "$f"
      file "$f"
      readelf -h "$f" || :
      readelf -l "$f" | grep -F 'interpreter' || :
    done
  )
  printf '\n=== SquashFS inventory, including device nodes and links ===\n'
  unsquashfs -lln -o 1440866 sample.fw
} > "$O/layout.txt" 2>&1

wait_idle() {
  for i in $(seq 1 120); do
    if ! pgrep -a qemu-system >/dev/null; then return 0; fi
    sleep 2
  done
  echo 'QEMU already running, no new VM started' >&2
  return 3
}
if [ "${1:-all}" = all ]; then
wait_idle
pgrep -a qemu-system > "$O/qemu.before.txt" && { cat "$O/qemu.before.txt"; exit 3; }
(
  cd "$HOME/IotAgentQemu"
  "$HOME/.conda/envs/iotverify/bin/python" "$RUN/emu_boot_probe.py" --help > "$O/help.txt" 2>&1
  date -Is > "$O/boot.time"
  rc=0
  "$HOME/.conda/envs/iotverify/bin/python" "$RUN/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$O/boot.exit"
  date -Is >> "$O/boot.time"
)
pgrep -a qemu-system > "$O/qemu.after-probe.txt" || :

wait_idle
cp -a "$R" "$W/harness-root"
test "$(readlink "$W/harness-root/sys")" = /var/sys
unlink "$W/harness-root/sys"
mkdir "$W/harness-root/sys"
pgrep -a qemu-system && exit 3
(
  cd "$HOME/IotAgentQemu"
  date -Is > "$O/retry.time"
  rc=0
  "$HOME/.conda/envs/iotverify/bin/python" "$RUN/emu_boot_probe.py" --rootfs "$W/harness-root" --probe "GET /" --json "$O/retry.json" > "$O/retry.log" 2>&1 || rc=$?
  echo "$rc" > "$O/retry.exit"
  date -Is >> "$O/retry.time"
)
pgrep -a qemu-system > "$O/qemu.after-retry.txt" || :

fi
deb=busybox-static_1.30.1-4_mips.deb
mirror=https://archive.debian.org/debian
curl -q -fSs --retry 2 --max-time 60 "$mirror/pool/main/b/busybox/$deb" -o "$W/$deb"
# Original check used https://archive.debian.org/debian/dists/buster/main/binary-mips/Packages.xz
echo "7dcb0c063198fe3e2651f3bf72a6cd9c3668317b913b65fbdc4702deac0c354f  $W/$deb" | sha256sum -c -
dpkg-deb -x "$W/$deb" "$W/tools"
{
  date -Is
  uname -smr
  qemu-system-mips --version
  python --version
  go version
  curl -q --version | head -1
  file "$W/tools/bin/busybox"
  sha256sum sample.fw emu_boot_probe.py "$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness/vm_substrate.py" "$HOME/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta" "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko "$W/tools/bin/busybox" "$W/$deb"
  (cd "$R"; sha256sum bin/{busybox,boa,flash,webs} etc/profile etc/boa.conf web/{index,update,welcome}.htm)
} > "$O/environment.txt"
(
  cd "$R"
  echo '=== Firmware launch references (line numbers) ==='
  grep -nE '^(/bin/ln -s /web|/bin/russia_storage|router_check|generate_conf|set_def_conf|/bin/logd|/bin/access_manager|webs&|/bin/restart_webs)' etc/profile
  grep -n 'boa -p' bin/webs
  grep -nE '^(Port |ServerName |DirectoryIndex )' etc/boa.conf
  ls -l sbin/init bin/sh sys tmp bin/webs bin/boa
  file web/{index,update,welcome}.htm
) > "$O/startup.txt"

if [ "${1:-all}" != web ]; then
kdeb=linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb
curl -q -fSs --retry 2 --max-time 100 "https://archive.debian.org/debian/pool/main/l/linux/$kdeb" -o "$W/$kdeb"
echo "2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb  $W/$kdeb" | sha256sum -c -
dpkg-deb -x "$W/$kdeb" "$W/linux"
cmp "$W/linux/boot/vmlinux-4.19.0-21-4kc-malta" "$HOME/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta"
fi
for mode in "${modes[@]}"; do
  python "$O/pack.py" "$mode"
  wait_idle
  python "$O/run.py" "$mode"
done
if [ "${1:-all}" = web ]; then selected=verified; else selected=bridged; fi
python "$O/collect.py" "$selected"
cat "$O/http-summary.txt"
python "$O/audit.py" > "$O/checks.txt"
cat "$O/checks.txt"
