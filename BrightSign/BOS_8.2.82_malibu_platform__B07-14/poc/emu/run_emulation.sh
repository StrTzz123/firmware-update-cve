#!/bin/bash
# run_emulation.sh <pristine_rootfs> <work_dir> <malibu-8.2.82-update.bsfw> [out_dir]
#
# Level-2 (qemu-user) emulation of the UNMODIFIED vendor updater
# /usr/bin/check-for-update (aarch64) of BrightSign BOS 8.2.82, for CVE report B07-14.
#
#   <pristine_rootfs>  unsquashfs -d ... output of the v_ma_rootfs archive member
#   <work_dir>         scratch dir; a jailed copy of the rootfs is created in it
#   [out_dir]          where the captured outputs are written (default: <work_dir>/out)
#
# Per case the jailed rootfs gets a synthetic device state (/proc/boardid with
# Secure-keys 0 or 1, /proc/mtd, /dev/mtdN), the archive under test is placed on the
# "USB stick" (/storage/usb) and the vendor updater is run exactly as the vendor's
# hotplug script runs it:  check-for-update --scan /storage/usb
# Each case runs in its own user+mount+network+PID namespace inside a chroot, with an
# empty network stack and no real root, so neither the updater nor the script it
# launches can reach the host or the network.
set -u
PRISTINE=$1
WORK=$2
FW=$3
OUT=${4:-$WORK/out}
HERE=$(cd "$(dirname "$0")" && pwd)
POC=$(cd "$HERE/.." && pwd)
RD=$(cd "$POC/.." && pwd)
R=$WORK/rootfs
PY=/usr/bin/python3
QEMU=/usr/bin/qemu-aarch64

build() {     # cross-compile the two emulation helpers (host tools only)
    mkdir -p "$WORK"
    [ -x "$WORK/xh" ] || gcc -static -O2 -o "$WORK/xh" "$HERE/xh.c"
    [ -f "$WORK/ioctl_shim.so" ] || clang --target=aarch64-linux-gnu -fuse-ld=lld -nostdlib \
        -shared -fPIC -O2 -Wl,--hash-style=both -o "$WORK/ioctl_shim.so" "$HERE/ioctl_shim.c"
}

jail() {      # copy of the vendor rootfs + emulation plumbing (no vendor file is modified)
    rm -rf "${R:?}"
    cp -a "$PRISTINE" "$R"
    mkdir -p "$R/tmp/xh/usr/bin" "$R/storage/usb" "$R/storage/flash" "$R/run"
    cp "$QEMU" "$R/tmp/qemu-aarch64"                       # static x86-64 qemu-user
    cp "$WORK/ioctl_shim.so" "$R/tmp/ioctl_shim.so"        # guest LD_PRELOAD: MTD ioctl answers
    cp "$WORK/xh" "$R/tmp/xh/usr/bin/busybox.nosuid"       # native exec trampoline
    for l in bin/sh usr/bin/id usr/bin/uname; do           # repoint 3 symlinks at the trampoline
        rm -f "${R:?}/${l:?}" && ln -s /tmp/xh/usr/bin/busybox.nosuid "${R:?}/${l:?}"
    done
}

run_case() {  # run_case <name> <secure-keys 0|1> <archive> <device version>
    local name=$1 sk=$2 arc=$3 ver=$4
    sh "$HERE/mkdevice.sh" "$R" "$sk" > /dev/null
    rm -f "${R:?}/run/"* "${R:?}/storage/usb/"* "${R:?}/dev/kmsg" "${R:?}/var/run/"*
    echo "$ver" > "$R/etc/brightsign-version"
    cp "$arc" "$R/storage/usb/$(basename "$arc")"
    {
        echo "### case $name: /proc/boardid Secure-keys=$sk, archive $(basename "$arc") ($(stat -c %s "$arc") bytes), device firmware $ver"
        echo "### archive members: $(python3 -I "$POC/bsfw.py" members "$arc" | tail -n +2 | head -n -1 | awk '{print $1}' | tr '\n' ' ')"
        echo "### archive sha256: $(sha256sum "$arc" | cut -c1-64)"
        echo "### updater under test: usr/bin/check-for-update (unmodified vendor binary, aarch64) sha256: $(sha256sum "$R/usr/bin/check-for-update" | cut -c1-64)"
        echo "### synthetic /proc/boardid:"; sed 's/^/###   /' "$R/proc/boardid"
        echo "### command: unshare -Urmnpf --kill-child python3 chroot_exec.py <jailed rootfs> --preload /tmp/ioctl_shim.so \\"
        echo "###             --bind /dev/null:/dev/null -- /tmp/qemu-aarch64 -L / /usr/bin/check-for-update --scan /storage/usb"
        echo "### --- output of the vendor updater ---"
        timeout 900 unshare -Urmnpf --kill-child "$PY" "$HERE/chroot_exec.py" "$R" \
            --preload /tmp/ioctl_shim.so --bind /dev/null:/dev/null -- \
            /tmp/qemu-aarch64 -L / /usr/bin/check-for-update --scan /storage/usb 2>&1
        echo "### --- exit status: $? ---"
        echo "### /storage/usb after: $(cd "$R/storage/usb" && ls | tr '\n' ' ')"
        echo "### /run after: $(cd "$R/run" && ls | tr '\n' ' ')"
        if [ -f "$R/run/apply-firmware-update.sh" ]; then
            echo "### /var/run/apply-firmware-update.sh written by the updater ($(stat -c '%s bytes, mode %a' "$R/run/apply-firmware-update.sh")):"
            sed 's/^/###   | /' "$R/run/apply-firmware-update.sh"
        else
            echo "### /var/run/apply-firmware-update.sh: not created"
        fi
        if [ -f "$R/run/pwned_marker" ]; then
            echo "### /var/run/pwned_marker (written by the attacker's applyfw.sh):"
            sed 's/^/###   > /' "$R/run/pwned_marker"
        else
            echo "### /var/run/pwned_marker: not created"
        fi
        rm -f "${R:?}/dev/kmsg"
    } > "$OUT/$name.txt" 2>&1
    echo "== $name (exit $(sed -n 's/^### --- exit status: //p' "$OUT/$name.txt"))"
    sed -n '/^### --- output/,/^### \/run after/p' "$OUT/$name.txt" | cut -c1-150
}

build
mkdir -p "$OUT" "$WORK/poc"
python3 -I "$POC/build_poc.py" "$WORK/poc" "$FW" > "$OUT/poc_archives.txt"
jail
run_case R1-unsigned_on_insecure_device   0 "$WORK/poc/unsigned-poc.bsfw"    8.2.82
run_case R2-unsigned_on_secure_device     1 "$WORK/poc/unsigned-poc.bsfw"    8.2.82
run_case R3-badhash_on_insecure_device    0 "$WORK/poc/badhash-poc.bsfw"     8.2.82
run_case R4-fakesig_on_insecure_device    0 "$WORK/poc/fakesig-poc.bsfw"     8.2.82
run_case R5-tampered_on_insecure_device   0 "$WORK/poc/tampered-original.bsfw" 8.2.75
run_case R6-genuine_on_secure_device      1 "$FW"                            8.2.75
run_case R7-patched_nosig_on_insecure     0 "$WORK/poc/patched-official-nosig.bsfw" 8.2.75
run_case R8-patched_stalesig_on_secure    1 "$WORK/poc/patched-official-stalesig.bsfw" 8.2.75
pgrep -af "qemu-aarch64|check-for-update" | grep -v pgrep || echo "no qemu/updater process left"
echo "outputs: $OUT"
