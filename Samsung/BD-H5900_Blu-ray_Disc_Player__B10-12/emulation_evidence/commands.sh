#!/usr/bin/env bash
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B10-12
export LAB="$PWD"
umask 077
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$LAB/_work/tmp" XDG_CACHE_HOME="$LAB/_work/cache" XDG_CONFIG_HOME="$LAB/_work/config"
export LC_ALL=C
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-12/out/commands.sh'
# For replay, keep original observations and write a new dated directory.
OUT="$LAB/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
export OUT
mkdir "$OUT"
echo "Replay logs in $OUT"
mkdir -m 700 "$LAB/_work" || { echo "Existing _work, no changes made to it." >&2; exit 1; }
finish_run() {
    local result=$?
    trap - EXIT
    cd "$LAB"
    sha256sum sample.fw > "$OUT/sample.after.sha256"
    cmp "$OUT/sample.before.sha256" "$OUT/sample.after.sha256" || result=1
    pgrep -a qemu-system > "$OUT/qemu.after.txt" || :
    if grep -q -- '-name B10-12-' "$OUT/qemu.after.txt"; then
        echo 'A B10-12 guest remains. Inspect the recorded PID before cleanup.' >&2
        result=1
    else
        rm -rf -- "$LAB/_work"
    fi
    date -Is > "$OUT/end.txt"
    exit "$result"
}
trap finish_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" out
date -Is > "$OUT/start.txt"
pgrep -a qemu-system > "$OUT/qemu.before.txt" || :
sha256sum sample.fw > "$OUT/sample.before.sha256"
{
  sha256sum -c "$LAB/out/sample.before.sha256"
  file sample.fw
  cat "$OUT/sample.before.sha256"
  7z l sample.fw
  7z x -y -o_work sample.fw
} > "$OUT/layout.txt" 2>&1
FW=_work/B-HM60BSPWWB-1016.3.RUF
{
  file "$FW"
  wc -c "$FW"
  od -Ax -tx1z -N 384 "$FW"
  tail -c 256 "$FW" | od -Ax -tx1z
} >> "$OUT/layout.txt" 2>&1
binwalk "$FW" > "$OUT/binwalk.txt" 2>&1
cat "$OUT/binwalk.txt" >> "$OUT/layout.txt"
R="$LAB/_work/rootfs"
dd if="$FW" of=_work/zImage.vendor bs=1M iflag=skip_bytes,count_bytes skip=426576 count=1531716 status=none
unsquashfs -s -offset 3955696 "$FW" >> "$OUT/layout.txt" 2>&1
unsquashfs -ll -offset 3955696 "$FW" >> "$OUT/layout.txt" 2>&1
rc=0
unsquashfs -no-xattrs -p 4 -no-progress -d "$R" -offset 3955696 "$FW" > "$OUT/unsquashfs.log" 2>&1 || rc=$?
echo "unsquashfs exit $rc" >> "$OUT/unsquashfs.log"
test -d "$R"
file _work/zImage.vendor >> "$OUT/layout.txt"
(cd "$R"; find . -type f -print0 | sort -z | xargs -0 file) > "$OUT/files.txt"
cat "$OUT/files.txt" >> "$OUT/layout.txt"
(
  cd "$R"
  for f in sbin/init bin/bash sbin/ipcd sbin/netinfd usr/local/bin/bdpprog usr/local/bin/dialserver usr/local/bin/browserstub; do
    echo "=== /$f ==="
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
    readelf -d "$f" | grep -E 'NEEDED|RPATH|RUNPATH' || :
  done
  echo '=== /usr/local/bin/run_dialserver.sh ==='
  cat usr/local/bin/run_dialserver.sh
) >> "$OUT/layout.txt" 2>&1
export GOCACHE="$XDG_CACHE_HOME/go-build" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
PY="$HOME/.conda/envs/iotverify/bin/python"
(
  cd ~/IotAgentQemu
  rc=0
  "$PY" "$LAB/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$OUT/boot.exit"
)
if [[ ! -e "$OUT/boot.json" ]] && "$PY" -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then
  cp "$OUT/boot.log" "$OUT/boot.json"
fi
export KDIR="$HOME/datasets/kernels/arm_virt"
export KERNEL="$KDIR/vmlinuz-6.1.0-50-armmp"
qemu-system-arm --version > "$OUT/qemu.version.txt"
qemu-system-arm -machine help > "$OUT/qemu.machines.txt"
"$PY" - <<'PY' >> "$OUT/layout.txt"
import zlib, re
k = zlib.decompress(open('_work/zImage.vendor','rb').read()[443961-426576:],31)
print('=== Vendor kernel / embedded newc ===')
print(re.search(rb'Linux version [^\0\n]+',k).group().decode())
p = k.index(b'070701')
while k[p:p+6] == b'070701':
    h = [int(k[p+6+i*8:p+14+i*8],16) for i in range(13)]
    name = k[p+110:p+110+h[11]-1]
    print(hex(p), name.decode(), oct(h[1]), h[6])
    if name == b'TRAILER!!!': break
    p = (((p+110+h[11]+3)&~3)+h[6]+3)&~3
PY
(
  set -x
  rc=0
  timeout --kill-after=3s 12s qemu-system-arm -name B10-12-vendor -M virt -cpu cortex-a15 -accel tcg -smp 1 -m 512M -display none -monitor none -serial stdio -nic none -no-reboot -kernel _work/zImage.vendor -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1' < /dev/null >"$OUT/console.vendor.log" 2>"$OUT/qemu.vendor.stderr" || rc=$?
  echo "$rc" >"$OUT/qemu.vendor.exit"
) 2>"$OUT/vendor.command.log"
DEB=busybox-static_1.35.0-4+deb12u1+b1_armel.deb
curl -q -fsSL --retry 2 --max-time 60 "https://deb.debian.org/debian/pool/main/b/busybox/$DEB" -o "_work/$DEB"
sha256sum "_work/$DEB" "$KERNEL" "$KDIR"/modules/{failover,net_failover,virtio_mmio,virtio_net,virtio-rng}.ko > "$OUT/tools.sha256"
echo "061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  _work/$DEB" | sha256sum -c - >> "$OUT/busybox.check"
dpkg-deb -x "_work/$DEB" _work/bb
file _work/bb/bin/busybox >> "$OUT/layout.txt"
(cd "$R"; find . -type l -printf '%p -> %l\n' | sort) > "$OUT/symlinks.txt"
cat "$OUT/symlinks.txt" >> "$OUT/layout.txt"
(cd "$R"; find . -mindepth 1 -print0 | sort -z | cpio --null --reproducible --owner=0:0 -o -H newc 2> "$OUT/cpio.log" | gzip -1n) > _work/firmware.cpio.gz
mkdir -p _work/overlay/{dev,proc,sys,etc,lab,tmp,root,var/run,var/log,run,mnt,misc,acfg,dev/pts}
cp _work/bb/bin/busybox _work/overlay/lab/
cp "$KDIR"/modules/{virtio_mmio,virtio_net,virtio-rng,failover,net_failover}.ko _work/overlay/lab/
ln -sf busybox _work/overlay/lab/sh
install -m 755 out/guest-init _work/overlay/init
bash out/pack.sh
(
  set -x
  rc=0
  timeout -k 3s 22s qemu-system-arm -name B10-12-init -M virt -cpu cortex-a15 -accel tcg -smp 2 -m 1024M -display none -monitor none -serial stdio -nic none -no-reboot -kernel "$KERNEL" -initrd _work/boot.cpio -append 'console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=-1' < /dev/null >"$OUT/console.init.log" 2>"$OUT/qemu.init.stderr" || rc=$?
  echo "$rc" >"$OUT/qemu.init.exit"
) 2>"$OUT/init.command.log"
printf '%s\n' 'id:3:initdefault:' 'rc:3:once:/lab/rc' > _work/overlay/etc/inittab
printf '%s\n' '127.0.0.1 localhost' '10.0.2.15 b10-12' > _work/overlay/etc/hosts
printf '%s\n' 'root:x:0:0:root:/root:/bin/sh' > _work/overlay/etc/passwd
printf '%s\n' 'root:x:0:' > _work/overlay/etc/group
# Earlier attempts are archived separately. Set ALL_TRIALS=1 to repeat those too.
run_trial() {
  local source_dir="$1" log_dir="$2"
  install -m 755 "$source_dir/guest-rc" _work/overlay/lab/rc
  bash out/pack.sh
  "$PY" "$source_dir/run_vm.py" "$log_dir"
}
if [[ "${ALL_TRIALS:-0}" == 1 ]]; then
  for stage in attempt1 attempt2; do
    run_trial "out/$stage" "$OUT/$stage"
  done
fi
run_trial out "$OUT"
