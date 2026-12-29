#!/bin/bash
# B13-23 (C-Data FD704GW-DAG-Z760) full-system emulation of the telnet.gch PoC.
#
# usage: run.sh <scratch_dir> <ubi_image> [stage]        stages: poc (default) | ab | ab3 | ab4
#   <ubi_image>  bytes 3842992..28218576 of the firmware file (the UBI area holding the UBIFS rootfs):
#                tail -c +3842993 ZTE128_EGX_Z_HGU_V1.0.9_210304_1707_X169_SNand_WB.bin | head -c 24117248 > ubi.bin
#                sha256 8453c7ca9fc26e57e79c7eb9a2f559245fc9b4c869f3327bb9922a3d190c46a5
# Needs: ~/.conda/envs/iotverify (python, ubireader), ~/datasets/kernels/arm_virt (Debian armmp kernel +
# virtio modules), /usr/bin/qemu-system-arm, curl.  Everything is written under <scratch_dir> and
# ./evidence/<stage>/; the firmware file itself is never modified.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
S=$(realpath -m "${1:?scratch dir}"); UBI=$(realpath "${2:?ubi image}"); STAGE=${3:-poc}
case "$STAGE" in
	poc)  OBS=observe_poc.sh;;   # httpd only; 12 unauthenticated GETs, telnetd started at the end
	ab)   OBS=observe_ab.sh;;    # httpd + telnetd up first; wrong password, then hard-coded password
	ab3)  OBS=observe_ab3.sh;;   # running telnetd: control cmd=0, disable cmd=0, enable cmd=1
	ab4)  OBS=observe.sh;;       # httpd only; telnetd restarted after each stage (flag readback attempt)
	*) echo "unknown stage '$STAGE'" >&2; exit 2;;
esac
export LAB="$S/vm" W="$S/vm/_work" OUT="$S/vm/out" KDIR="$HOME/datasets/kernels/arm_virt"
export ROOT="$S/rootfs/1637422566/rootfs"
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" TMP="$W/tmp" PY="$HOME/.conda/envs/iotverify/bin/python"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077; ulimit -c 0
mkdir -p "$W/tmp" "$OUT/pon" "$S/rootfs"
if [ ! -d "$ROOT" ]; then
	ubireader_extract_files -o "$S/rootfs" "$UBI" > "$S/extract.log" 2>&1 || true   # device nodes fail as non-root
fi
cp "$UBI" "$W/ubi.bin"
for f in metadata.py prepare.py mkinitrd.py runvm.py; do cp "$HERE/$f" "$OUT/$f"; done
cp "$HERE/pon/early.sh" "$HERE/pon/board.sh" "$OUT/pon/"
cp "$HERE/pon/$OBS" "$OUT/pon/observe.sh"
cd "$LAB"
"$PY" "$OUT/metadata.py" > "$OUT/layout.txt" 2> "$OUT/metadata.err"; tail -1 "$OUT/layout.txt"
"$PY" "$OUT/prepare.py" pon          # rcS: skip board-driver scripts / mtd10 / setmac (initramfs copy only)
"$PY" "$OUT/mkinitrd.py" pon         # newc initramfs from the UBIFS rootfs + /lab helper scripts
"$PY" "$OUT/runvm.py" "$STAGE"       # boots QEMU once, sends the curl probes, closes the VM
rm -rf "$HERE/evidence/$STAGE"; mkdir -p "$HERE/evidence"; cp -r "$OUT/evidence/$STAGE" "$HERE/evidence/$STAGE"
echo "evidence copied to $HERE/evidence/$STAGE"
