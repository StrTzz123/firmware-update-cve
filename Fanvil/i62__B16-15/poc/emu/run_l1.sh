#!/bin/bash
# Level 1: two full-system QEMU runs, one VM at a time, loopback-only networking. Run from the work directory
# (see README): bash <poc>/emu/run_l1.sh <poc dir> <kernel dir (arm_virt)> <evidence dir>
#   (a) vendor userland in maintenance mode: upload the images to the unauthenticated upgrade CGI
#   (b) boot the attacker-built rootfs (the one packed into t3_tampered_restamped.z)
P="$1"; K="$2"; OUT="$3"; PY="${PY:-$HOME/.conda/envs/iotverify/bin/python}"
mkdir -p "$OUT"
{
echo "# $(date -Is)  host: $(uname -srm)  $(qemu-system-arm --version | head -1)  cwd: $(basename "$PWD") (work dir)"
echo "# (a) vendor userland, maintenance mode"
echo "\$ ROOTFS= OUT=guest.cpio.gz bash poc/emu/stage.sh . $K maintenance"
ROOTFS= OUT="$PWD/guest.cpio.gz" bash "$P/emu/stage.sh" "$PWD" "$K" maintenance
echo "\$ python poc/emu/vm_poc.py --cpio guest.cpio.gz --kernel vmlinuz-6.1.0-50-armmp --img img --out <evidence>/l1_fullsystem --guest-cmd"
"$PY" "$P/emu/vm_poc.py" --cpio "$PWD/guest.cpio.gz" --kernel "$K/vmlinuz-6.1.0-50-armmp" --img "$PWD/img" --out "$OUT/l1_fullsystem" --guest-cmd
echo
echo "# (b) attacker-built rootfs (pocfs), vendor demo.sh untouched"
echo "\$ ROOTFS=pocfs OUT=guest_poc.cpio.gz bash poc/emu/stage.sh . $K normal"
ROOTFS="$PWD/pocfs" OUT="$PWD/guest_poc.cpio.gz" bash "$P/emu/stage.sh" "$PWD" "$K" normal
echo "\$ python poc/emu/vm_poc.py --boot-only --cpio guest_poc.cpio.gz --kernel vmlinuz-6.1.0-50-armmp --img img --out <evidence>/l1_forged_boot"
"$PY" "$P/emu/vm_poc.py" --boot-only --cpio "$PWD/guest_poc.cpio.gz" --kernel "$K/vmlinuz-6.1.0-50-armmp" --img "$PWD/img" --out "$OUT/l1_forged_boot"
echo "# $(date -Is) done; leftover QEMU processes of this PoC: $(pgrep -a qemu-system | grep -c 'B16-15-poc')"
} 2>&1 | tee "$OUT/l1_driver_stdout.txt"
