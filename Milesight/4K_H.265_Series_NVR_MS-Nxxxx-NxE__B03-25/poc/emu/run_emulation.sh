#!/bin/bash
# run_emulation.sh <pristine_rootfs> <work_dir> <vendor_image> [out_dir]
#
# Level-2 (qemu-user) emulation of the UNMODIFIED vendor updater /opt/app/bin/update (aarch64)
# of Milesight NVR firmware 78.9.0.19-r9, for CVE report B03-25.
#
#   <pristine_rootfs>  extracted rootfs (opt/app/bin/update still the vendor file)
#   <work_dir>         scratch; xl (launcher) is built and the jailed copy of the rootfs created here
#   <vendor_image>     MSFImage_78.9.0.19-r9 as downloaded (read-only)
#   [out_dir]          captured outputs (default <work_dir>/out)
#
# Cases (all run `update -u <image>` exactly as msupdate does on the device, except that the
# path is given as argument instead of /dev/shm/updateFM.bin):
#   R1-genuine     vendor image                     -> CRCs ok, flashed
#   R2-tampered    1 string changed, CRC left stale -> rejected by check_img_crc
#   R3-forged      cmd+ker+rootfs changed, CRC32 restamped -> accepted and flashed
set -u
PRISTINE=$1; WORK=$2; FW=$3; OUT=${4:-$WORK/out}
HERE=$(cd "$(dirname "$0")" && pwd)
POC=$(cd "$HERE/.." && pwd)
R=$WORK/rootfs
QEMU=/usr/bin/qemu-aarch64
ulimit -c 0

build() {
    mkdir -p "$WORK" "$OUT"
    [ -x "$WORK/xl" ] || gcc -static -O2 -o "$WORK/xl" "$HERE/xl.c"
    rm -rf "${R:?}"; cp -a "$PRISTINE" "$R"
    sh "$HERE/make_jail.sh" "$R" "$WORK/xl" "$HERE/env_device.txt" > "$OUT/jail.txt" 2>&1
    cp "$HERE/case.sh" "$R/lab/case.sh"
    python3 -I "$POC/forge_poc.py" "$FW" "$WORK/pocimg" > "$OUT/forge.txt" 2>&1
    python3 -I "$POC/msf_tool.py" info "$FW" > "$OUT/msf_info_vendor.txt" 2>&1
    python3 -I "$POC/msf_tool.py" info "$WORK/pocimg/forged-crc-only.bin" > "$OUT/msf_info_forged.txt" 2>&1
    python3 -I "$POC/msf_tool.py" info "$WORK/pocimg/tampered-norestamp.bin" > "$OUT/msf_info_tampered.txt" 2>&1
}

reset() {       # pristine eMMC stand-ins for every case
    for i in 1 3 4 5 6 7 8 9 10 11; do rm -f "${R:?}/dev/mmcblk1${i:?}"; : > "$R/dev/mmcblk1p$i"; done
    rm -f "${R:?}/tmp/xl.log" "${R:?}/tmp/ext4fs.tar.tgz" "${R:?}/dev/shm/"*
}

run_case() {    # run_case <name> <image>
    local name=$1 img=$2
    reset
    cp "$img" "$R/lab/$(basename "$img")"
    {
        echo "### case $name: image $(basename "$img"), $(stat -c %s "$img") bytes, sha256 $(sha256sum "$img" | cut -c1-64)"
        echo "### jail: unshare -Urmn --kill-child python3 jail_exec.py <rootfs> -- /tmp/qemu-aarch64 -L / /bin/busybox sh /lab/case.sh $(basename "$img")"
        timeout -k 5 900 unshare -Urmn --kill-child python3 "$HERE/jail_exec.py" "$R" -- \
            /tmp/qemu-aarch64 -L / /bin/busybox sh /lab/case.sh "$(basename "$img")" 2>&1
        echo "### sha256 of the flashed kernel stand-in /dev/mmcblk1p5: $(sha256sum "$R/dev/mmcblk1p5" | cut -c1-64)"
    } > "$OUT/$name.txt" 2>&1
    echo "== $name: $(sed -n 's/^### updater exit status: //p' "$OUT/$name.txt")"
}

build
run_case R1-genuine    "$FW"
run_case R2-tampered   "$WORK/pocimg/tampered-norestamp.bin"
run_case R3-forged     "$WORK/pocimg/forged-crc-only.bin"
{ pgrep -a qemu-aarch64 || echo "no qemu-user process left"; } > "$OUT/processes.txt"
echo "outputs: $OUT"
