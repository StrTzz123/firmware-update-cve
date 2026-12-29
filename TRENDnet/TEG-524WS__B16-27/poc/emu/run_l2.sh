#!/bin/bash
# B16-27 / TRENDnet TEG-524WS - Level 2 (qemu-user) run of the vendor update gate.
#
#   run_l2.sh <vendor.zip> <scratch dir>
#
# Unpacks the official 2.10.024 squashfs (ISS.exe + lib/), builds the entry-patch
# harness (patch_iss.py), forges the test images (make_images.py) and runs every
# image through the vendor's CmFirmwareWriteFile() under qemu-mips inside a
# bubblewrap jail (own PID / net / IPC / UTS namespaces, no host /proc, read-only
# root, no MTD devices).  Logs land in <scratch>/out/*.log, summary in
# <scratch>/out/summary.txt.
set -u
ZIP=$(realpath -m "$1")
S=$(realpath -m "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
POC=$(cd "$HERE/.." && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH

mkdir -p "$S/img" "$S/harness" "$S/jail" "$S/out" "$S/rootfs_v2"

echo "== unpack"
$PY -I "$POC/unpack_check.py" "$ZIP" "$S/parts" > "$S/out/unpack_check.txt" || exit 3
unsquashfs -n -no-progress -no-xattrs -d "$S/rootfs_v2" "$S/parts/TRENDNET-2-10-024-FW_squashfs.bin" \
    'lib' 'usr/bin/ISS.exe' > "$S/out/unsquashfs.log" 2>&1
[ -x "$S/rootfs_v2/usr/bin/ISS.exe" ] || { echo "unsquashfs failed"; cat "$S/out/unsquashfs.log"; exit 3; }
echo "== build harness"
$PY -I "$HERE/patch_iss.py" "$S/rootfs_v2/usr/bin/ISS.exe" "$S/harness/ISS.exe" "$S/harness" \
    > "$S/out/patch_report.txt" || exit 4
echo "== forge images"
$PY -I "$POC/make_images.py" "$ZIP" "$S/img" > "$S/out/images.txt" || exit 5

J="$S/jail"
mkdir -p "$J/lib" "$J/img" "$J/tmp" "$J/proc" "$J/dev"
cp "$S/harness/ISS.exe" "$J/ISS.exe"
chmod 755 "$J/ISS.exe"        # qemu-user refuses to load an ELF without the x bit
cp -a "$S/rootfs_v2/lib/." "$J/lib/"
cp "$S"/img/*.hex "$J/img/"
cp /usr/bin/qemu-mips "$J/qemu"

run_case() {   # name, image, extra driver args...
    local name=$1 img=$2
    shift 2
    bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts \
        --die-with-parent --new-session \
        --ro-bind "$J" / --dev /dev --tmpfs /tmp \
        --chdir / -- /qemu -L / /ISS.exe "/img/$img" "$@" \
        > "$S/out/$name.log" 2>&1
    local rc=$?
    local verdict
    verdict=$(grep -a -o 'ACCEPTED\|REJECTED' "$S/out/$name.log" | tail -1)
    local why
    why=$(grep -a -o '"[A-Za-z][^"]*!"' "$S/out/$name.log" | tail -1)
    printf '%-20s rc=%-3s %-9s %s\n' "$name" "$rc" "${verdict:-CRASH/NOOUTPUT}" "${why:-}" >> "$S/out/summary.txt"
}

: > "$S/out/summary.txt"
run_case T1_vendor_v2        T1_vendor_v2.hex
run_case T2_forged_v2        T2_forged_v2.hex
run_case T2b_forged_min      T2b_forged_min.hex
run_case T3_badsum           T3_badsum.hex
run_case T4_type1            T4_type1.hex
run_case T5_product          T5_product.hex
run_case T5b_product_nomodel T5_product.hex empty_model=1
run_case T6_board8           T6_board8.hex
run_case T7_vendor_v1        T7_vendor_v1.hex
run_case T7c_vendor_v1_id0   T7_vendor_v1.hex fw_upgrade_image_id=0
run_case T8_vendor_v3        T8_vendor_v3.hex
cat "$S/out/summary.txt"
exit 0
