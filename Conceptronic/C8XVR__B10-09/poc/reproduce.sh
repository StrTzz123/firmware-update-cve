#!/usr/bin/env bash
# B10-09 (Conceptronic C8XVR V3.4.88) reproduction: offline decode / tamper of digicap.dav + QEMU emulation.
# Run from the report directory. Nothing from the firmware is executed outside QEMU.
#   exit 2: bad call / scratch already exists      exit 3: a PoC step failed
set -u -o pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
FW=${FW:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_10/conceptronic/C8XVR_V3.4.88_20180801.zip}
W=$PWD/_work
[ -e "$FW" ] || { echo "firmware not found: $FW" >&2; exit 2; }
[ -e "$W" ] && { echo "$W already exists, remove it first" >&2; exit 2; }
command -v qemu-system-arm >/dev/null || { echo "qemu-system-arm missing" >&2; exit 2; }
[ -e "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp" ] || { echo "armmp kernel missing" >&2; exit 2; }

echo "== [1/5] unpack (ZIP -> digicap.dav -> CramFS -> kernels -> initramfs)"
python3 -I poc/unpack.py "$FW" "$W" | tail -12 || { echo "unpack failed" >&2; exit 3; }
echo "== [2/5] decode the package metadata (fixed XOR key recovered from the file, plain byte-sum checksum)"
python3 -I poc/davtool.py info "$W" | sed -n '1,23p' || exit 3
echo "== [3/5] tamper a copy: metadata + payload, every integrity value kept consistent, no secret"
python3 -I poc/davtool.py tamper _work/digicap.dav _work/forged.dav || exit 3
echo "== [4/5] level-2: vendor /bin/ded (initramfs #1) under qemu-arm"
mkdir -p "$W/qemu-user"
for a in -h -d; do
  if [ "$a" = -h ]; then set -- "$W/rootfs1/bin/ded" -h; else set -- "$W/rootfs1/bin/ded" -d "$W/part1/start.sh" "$W/qemu-user/start.out"; fi
  timeout 30 qemu-arm -L "$W/rootfs1" "$@" 2>&1 | grep -v ld.so.cache
  echo "ded ${a} exit=${PIPESTATUS[0]}   (-d: vendor tool decrypts only through /dev/hikded, which the host lacks)"
done
echo "== [5/5] full-system: vendor initramfs #1 on qemu-system-arm virt (one VM, stopped by the script)"
timeout 150 python3 -I poc/emu/run_vm.py "$W" "$HOME/datasets/kernels/arm_virt" "$W/emu" 1 > "$W/emu.stdout" 2>&1
rc=$?
sed -n '/LAB_SNAPSHOT_BEGIN/,$p' "$W/emu.stdout"
echo "run_vm.py exit=$rc (0 = all console commands answered; read the verdict from the 'Open hikded fail' / 'uid=0' lines)"
echo "scratch left in $W - delete it when done"
