#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B04-25/out/commands.sh
# The original run is in out/. Replays get a separate subdirectory.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-25"
B=$PWD
W=$B/_work
O=$B/out
export TMPDIR=$W/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config GOCACHE=$W/gocache GOTELEMETRY=off
export LC_ALL=C
[[ "$(sha256sum sample.fw | cut -d' ' -f1)" = 65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93 ]] || { echo 'unexpected sample'; exit 1; }
[[ ! -e "$W" && ! -L "$W" ]] || { echo 'workspace in use'; exit 1; }
O=$(mktemp -d "$B/out/replay-XXXXXXXX")
export O
echo "Writing replay to $O"
mkdir "$W"
cleanup_b04() {
  cd "$B" || return
  {
    date -Is
    # The exact path limits process handling to this workspace.
    if pgrep -a qemu-system | grep -F -- "$W/" >/dev/null; then
      echo 'Workspace VM still in use, keeping files'
      return 1
    fi
    rm -rf -- "$W"
    test ! -e "$W" && echo '_work removed'
    sha256sum sample.fw
    pgrep -a qemu-system | cut -d' ' -f1,2 || echo 'no qemu-system process'
  } > "$O/cleanup.txt" 2>&1
}
trap cleanup_b04 EXIT
wait_for_idle() {
  local i
  for i in {1..60}; do
    if ! pgrep -a qemu-system >/dev/null; then return 0; fi
    sleep 3
  done
  echo 'QEMU still active'; return 1
}
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$O"
{
  date -Is
  uname -sm
  sha256sum sample.fw
  file sample.fw
  unzip -l sample.fw
  unzip -o sample.fw 'ultra_stream_hdmi_rev_?_1_5_372.mwf' -d "$W"
  for fw in "$W"/*.mwf; do
    sha256sum "$fw"
    file "$fw"
    od -Ax -tx1z -N256 "$fw"
  done
} > "$O/layout.txt" 2>&1
binwalk "$W"/*.mwf > "$O/binwalk.txt" 2>&1
(cd "$B" && python -u out/unpack.py) >> "$O/layout.txt" 2>&1
{
  for rev in c d e; do
    echo "=== $rev: rootfs ELF and startup ==="
    (cd "$W/$rev/rootfs"; ls -l init sbin/init bin/busybox bin/sh etc/rc{S,5}.d
      cat etc/mw-release etc/inittab etc/fstab
      for exe in bin/busybox.nosuid usr/bin/sbox usr/bin/sc-control usr/sbin/nginx usr/sbin/dropbearmulti; do
        if [[ -f "$exe" && ! -L "$exe" ]]; then
          sha256sum "$exe"; file "$exe"; readelf -h "$exe"; readelf -A "$exe"; readelf -d "$exe" | grep NEEDED || :
        fi
      done
    )
  done
} >> "$O/layout.txt" 2>&1
K="$HOME/datasets/kernels/arm_virt"
{
  qemu-system-arm --version
  file "$W/e/kernel@1" "$K/vmlinuz-6.1.0-50-armmp"
  sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$K"/modules/{virtio_mmio,virtio_net,failover,net_failover}.ko
  grep -E '^(CONFIG_(ARM_PSCI|AEABI|RD_XZ|DEVTMPFS|VIRTIO|VIRTIO_NET|VIRTIO_MMIO|JFFS2_FS|MTD|SERIAL_AMBA_PL011_CONSOLE))=' "$K"/config-6.1.0-50-armmp
  echo '=== Rev E appended DTB / module version ==='
  tail -c 17863 "$W/e/kernel@1" | strings | sed -n '1,14p'
  ls "$W/e/rootfs/lib/modules"
  echo '=== Rev E boot scripts and web service config ==='
  ( cd "$W/e/rootfs"
    for f in etc/init.d/{rcS,get-firmware-mode.sh,hi3516aload.sh,fpgafwload.sh,wtdgload.sh,nginx,sbox.sh} etc/nginx/nginx.conf usr/share/web-data/index.html; do
      echo "--- $f"; cat "$f"; echo
    done
    sha256sum usr/share/web-data/index.html usr/share/web-data/static/css/app.*css usr/share/web-data/static/js/{manifest,app,vendor}.*js
  )
} >> "$O/layout.txt" 2>&1
qemu-system-arm -machine help > "$O/machines.txt"
wait_for_idle
# Optional independent curl during the harness run. Resolve the transient port from its own VM.
(
  for n in {1..140}; do
    line=$(pgrep -a qemu-system | grep -F "$W/tmp/mvp_microvm_" | head -n 1 || true)
    port=$(echo "$line" | sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:8080([ ,].*)?$/\1/p')
    if [[ -n "$port" ]]; then
      sleep 7
      pid=${line%% *}
      if pgrep -a qemu-system | grep -Fqx "$line"; then
        { date -Is; echo "$line"; ss -ltnp | grep -F "pid=$pid," || true
          curl -q --noproxy '*' -siS --max-time 4 "http://127.0.0.1:$port/" || true
        } > "$O/helper-8080.txt" 2>&1
      fi
      break
    fi
    if [[ -e "$O/after-probe.txt" ]]; then break; fi
    sleep 1
  done
) &
watcher=$!
{ date -Is; pgrep -a qemu-system || echo 'no qemu-system process'; } > "$O/before-probe.txt"
rc=0
(
  cd "$HOME/IotAgentQemu" || exit 1
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-25/emu_boot_probe.py \
    --rootfs "$W/e/rootfs" --probe "GET /" --json "$O/boot.json" \
    > "$O/boot.log" 2>&1
) || rc=$?
{ date -Is; echo "emu_boot_probe.py exit=$rc"; pgrep -a qemu-system || echo 'no qemu-system process'; } > "$O/after-probe.txt"
wait "$watcher" || :
wait_for_idle
if pgrep -a qemu-system; then echo 'QEMU present, stopping here'; exit 1; fi
native=(qemu-system-arm -M virt,highmem=off -cpu cortex-a7 -m 512 -smp 1 -nographic -monitor none -serial stdio -no-reboot -nic none
  -kernel "$W/e/kernel@1" -initrd "$W/e/ramdisk@1" -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 rdinit=/init mw_total_mem=512 mw_os_mem=352')
{ date -Is; printf '%q ' timeout -k 4 20 "${native[@]}"; echo; } > "$O/vendor-run.txt"
rc=0
timeout -k 4 20 "${native[@]}" </dev/null > "$O/vendor-console.log" 2>"$O/vendor-stderr.log" || rc=$?
{ date -Is; echo "exit=$rc"; wc -c "$O/vendor-console.log"; pgrep -a qemu-system || echo 'no qemu-system process'; } >> "$O/vendor-run.txt"
K="$HOME/datasets/kernels/arm_virt"
mkdir -p "$W/add"/{etc/rcS.d,etc/rc5.d,lab}
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$W/add/lab/"
install -m 755 "$B/out/network.sh" "$W/add/etc/rcS.d/S01lab"
install -m 755 "$B/out/observe.sh" "$W/add/etc/rc5.d/S99zzobserve"
( cd "$W/add"; find lab etc/rcS.d/S01lab etc/rc5.d/S99zzobserve -print0 | cpio --null -o -H newc --owner=0:0 ) > "$W/extra.cpio"
cat "$W/e/ramdisk.cpio" "$W/extra.cpio" > "$W/run.cpio"
{
  echo '=== C/D/E comparisons ==='
  sha256sum "$W"/{c,d,e}/rootfs/{usr/bin/sbox,usr/sbin/nginx,etc/nginx/nginx.conf,usr/share/web-data/index.html,bin/busybox.nosuid}
  echo '=== Rev E guest VM overlay ==='
  cpio -itv --numeric-uid-gid < "$W/extra.cpio"
  sha256sum "$W/run.cpio"
} >> "$O/layout.txt" 2>&1
python out/run_vm.py
