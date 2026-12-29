#!/usr/bin/env bash
# B15-07 PoC driver: boots the unmodified USR3513 firmware in QEMU and drives the PoC.
#
#   run_vm.sh stage1 <work_dir> <out_dir>   stock SD card -> login checks -> crafted
#                                           firmware upload -> vendor updater reboots
#   run_vm.sh stage2 <work_dir> <out_dir>   first boot of the updated SD card
#
# <work_dir>/pkg must hold the extracted vendor zip (../scripts/unzip_fw.py) and
# <work_dir>/poc_fw.zip the crafted package (build_poc_fw.py). Between the two stages
# extract_sd.py reads <work_dir>/sd-fat.img into <work_dir>/sd-after and <out1>/sd.
# Only this script's own QEMU process is touched.
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
STAGE=$1; W=$2; O=$3
PORT=${PORT:-18057}
mkdir -p "$O"; O=$(cd "$O" && pwd); W=$(cd "$W" && pwd)
DISK=$W/sd-fat.img
CMDLINE="root=/dev/ram0 console=tty0 systemd.log_target=kmsg systemd.log_level=info earlyprintk=serial,ttyS1,115200,keep loglevel=8 panic=5 rw LABEL=boot rootimage=image-lspeed-quark.ext3 net.ifnames=0 biosdevname=0"
INITRD=core-image-minimal-initramfs-quark.cpio.gz

start_vm() {   # $1 kernel, $2 initrd, $3 extra kernel args, $4 hostfwd yes/no
  local fwd=()
  [ "$4" = yes ] && fwd=(-usb -netdev "user,id=lab,restrict=on,net=192.168.10.0/24,hostfwd=tcp:127.0.0.1:$PORT-192.168.10.250:80" -device usb-net,netdev=lab)
  : > "$O/console.log"; : > "$O/ttyS0.log"
  date -u +%FT%TZ > "$O/start.utc"
  timeout --kill-after=8 1500 qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 1024 -smp 1 \
    -no-reboot -display none -monitor none -pidfile "$W/vm.pid" \
    -serial "file:$O/ttyS0.log" -serial "file:$O/console.log" \
    -kernel "$1" -initrd "$2" -append "$CMDLINE $3" \
    -drive "if=none,id=card,file=$DISK,format=raw" -device sdhci-pci -device sd-card,drive=card \
    "${fwd[@]}" > "$O/qemu.log" 2>&1 &
  VM=$!
}
stop_vm() { kill -TERM "$VM" 2>/dev/null || true; wait "$VM" 2>/dev/null || true; }
trap 'stop_vm' EXIT
wait_for() {   # $1 = regexp, $2 = seconds
  local i=0
  while kill -0 "$VM" 2>/dev/null && [ $i -lt "$2" ]; do
    grep -aq -- "$1" "$O/console.log" && { echo "[vm] seen '$1' after ${i} s"; return 0; }
    sleep 1; i=$((i + 1))
  done
  echo "[vm] NOT seen '$1'"; return 1
}

if [ "$STAGE" = stage1 ]; then
  [ -e "$DISK" ] && { echo "refusing to reuse $DISK" >&2; exit 1; }
  $PY -I "$HERE/make_sd.py" "$W/pkg" "$DISK" | tee "$O/media.log"
  K=$W/pkg/bzImage; V=$W/pkg; OBS=$HERE/observe1.sh; FWD=yes
else
  # GRUB would load /bzImage and the initramfs from the (now updated) SD card: use those.
  K=$W/sd-after/bzImage; V=$W/sd-after; OBS=$HERE/observe2.sh; FWD=no
fi
ARGS="rdinit=/init-lab"
$PY -I "$HERE/make_initrd.py" "$V/$INITRD" "$OBS" "$HERE/b1507-observe.service" \
  "$W/initrd-$STAGE.cpio.gz" | tee "$O/initrd.log"

if [ "$STAGE" = stage1 ]; then
  start_vm "$K" "$W/initrd-stage1.cpio.gz" "$ARGS" "$FWD"
else
  start_vm "$K" "$W/initrd-stage2.cpio.gz" "$ARGS" "$FWD"
fi
wait_for "B1507-LAB: probe window open" 300 || true

if [ "$STAGE" = stage1 ]; then
  date -u +%FT%TZ > "$O/probe.utc"
  set +e
  $PY -I "$HERE/../poc_upload.py" --host 127.0.0.1 --port "$PORT" --host-header 192.168.10.250 \
    --timeout 1200 \
    --firmware "$W/poc_fw.zip" 2>&1 | tee "$O/http_poc.txt"
  echo "poc_upload.py exit=${PIPESTATUS[0]}" | tee -a "$O/http_poc.txt"
  set -e
fi

echo "[vm] waiting for the guest to finish..."
i=0
while kill -0 "$VM" 2>/dev/null && [ $i -lt 1500 ]; do
  sleep 5; i=$((i + 5))
  [ $((i % 60)) -eq 0 ] && echo "[vm] ${i} s: $(grep -a 'B1507-LAB' "$O/console.log" | tail -n 1 | tr -d '\r' | cut -c1-220)"
done
if kill -0 "$VM" 2>/dev/null; then echo "[vm] timeout, stopping QEMU"; stop_vm; fi
rc=0; wait "$VM" 2>/dev/null || rc=$?
echo "$rc" > "$O/qemu.exit"
date -u +%FT%TZ > "$O/end.utc"
tr -d '\r' < "$O/console.log" > "$O/console.clean.log"
echo "[vm] qemu exit code $rc; started $(cat "$O/start.utc"), ended $(cat "$O/end.utc")"
pgrep -a qemu-system | grep -F "$W/" || echo "[vm] no QEMU process left for $W"
