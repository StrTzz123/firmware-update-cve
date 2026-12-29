#!/usr/bin/env bash
# md5check.sh <lab_dir> <poc_tar.gz> <out_dir>   (Level 2, qemu-user)
#
# Runs the decision logic of the vendor's stage-2 MD5 gate (load_file_upgrade_md5_check, 0x1462f8)
# under qemu-arm with the vendor's own helper functions (see md5check_hook.c):
#   official package files + official manifest          -> gate verdict for the shipped package
#   forged PoC package files + unchanged manifest       -> the three gate-covered files still pass
#   tampered firmware + official manifest               -> gate rejects ("file is damaged")
#   tampered firmware + manifest rewritten by attacker  -> gate accepts (self-declared MD5)
# <lab_dir>/_work/guest is the runtime tree built by the Codex procedure (glibc, libssl 1.0.2,
# libcodecarm.so, SONAME stubs); the vendor binary is <lab_dir>/_work/guest/opt/app.reference.
set -euo pipefail
LAB="$1"; POC="$2"; OUT="$3"
W="$LAB/_work"
G="$W/guest"
mkdir -p "$OUT/obj" "$OUT/t"
HOOK="$OUT/obj/md5check_hook.so"
clang --target=arm-linux-gnueabihf -march=armv7-a -mfloat-abi=hard -nostdlib -shared -fPIC -fuse-ld=lld \
    -o "$HOOK" "$(dirname "$0")/md5check_hook.c"
file "$HOOK" | cut -c1-150
python3 -I "$(dirname "$0")/md5test_prep.py" "$W/rootfs" "$POC" "$OUT/t"   # builds poc/, tampered/, attacker manifest
V="$W/rootfs"; P="$OUT/t/poc"; T="$OUT/t/tampered"
run() {   # tag dir manifest files
    echo "\$ qemu-arm -L <guest> [LD_PRELOAD=md5check_hook.so POC_TAG=$1 POC_DIR=<dir> POC_XML=<manifest> POC_FILES=$4] /tmp/app"
    timeout 120 qemu-arm -L "$G" -E LD_PRELOAD="$HOOK" -E LD_LIBRARY_PATH="$G/lib" \
        -E "POC_TAG=$1" -E "POC_DIR=$2" -E "POC_XML=$3" -E "POC_FILES=$4" "$G/opt/app.reference" 2>&1 || echo "[exit status $?]"
}
{
    date -u
    echo "vendor firmware sha256 $(sha256sum < "$W/firmware.bin")"
    run official "$V" "$V/package" "d_remote;firmware;web"
    run poc-pkg "$P" "$P/package" "d_remote;firmware;web"
    run poc-pkg-rc.start "$P" "$P/package" rc.start
    run tampered-official-manifest "$T" "$V/package" firmware
    run tampered-attacker-manifest "$T" "$OUT/t/attacker_manifest.xml" firmware
} | tee "$OUT/md5check.log"
