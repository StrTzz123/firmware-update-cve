#!/bin/bash
# B05-21: Level-2 (qemu-user) verification.  Runs the vendor's own libglobals.so image check
# (checkCodeImage / fitFileCheck) under qemu-arm on the vendor rootfs, against the original
# firmware and against forged (unsigned) images made by forge.sh.
#
# usage: run_usermode.sh <extracted_rootfs> <harness_builddir> <original fit.itb> <forged dir> [transcript]
# <forged dir> is the workdir of forge.sh (forged.itb, forged_stale_md5.itb, forged_blobs.itb).
# The two 256-id sweeps take about 3 minutes under TCG.
set -uo pipefail
rootfs=$1; hdir=$2; orig=$3; forged=$4; out=${5:-/dev/stdout}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$hdir"
if ! bash "$here/chkimg/build.sh" "$rootfs" "$hdir" > "$hdir/build.log" 2>&1; then cat "$hdir/build.log"; exit 1; fi
[ -x "$hdir/chkimg" ] || { echo "harness build failed"; exit 1; }
Q="qemu-arm -L $rootfs $hdir/chkimg"
{
    echo "# host: $(uname -srm), $(qemu-arm --version | head -1)"
    echo "# guest: vendor rootfs (ARMv7 hard-float, glibc 2.21), vendor /lib/libglobals.so unmodified"
    echo "# sha256 of the images under test:"
    sha256sum "$orig" "$forged/forged.itb" "$forged/forged_stale_md5.itb" "$forged/forged_blobs.itb" | sed "s#$forged/##; s#$orig#vendor_firmware.bin#"
    echo
    echo '$ qemu-arm -L rootfs ./chkimg check vendor_firmware.bin      # vendor getBoardID(): no perleinit shm off-device'
    $Q check "$orig" | sed "s#$orig#vendor_firmware.bin#"
    echo
    echo '$ qemu-arm -L rootfs ./chkimg file vendor_firmware.bin forged.itb forged_stale_md5.itb forged_blobs.itb'
    $Q file "$orig" "$forged/forged.itb" "$forged/forged_stale_md5.itb" "$forged/forged_blobs.itb" | sed "s#$forged/##; s#$orig#vendor_firmware.bin#"
    echo
    echo '# device state: running firmware 5.0.G4, hwBuildID 42 (one of the six ids in the vendor image mask)'
    echo '$ qemu-arm -L rootfs ./chkimg board 42 vendor_firmware.bin forged.itb forged_stale_md5.itb forged_blobs.itb'
    $Q board 42 "$orig" "$forged/forged.itb" "$forged/forged_stale_md5.itb" "$forged/forged_blobs.itb" | sed "s#$forged/##; s#$orig#vendor_firmware.bin#"
    echo
    echo '$ qemu-arm -L rootfs ./chkimg board 7 forged.itb     # board id outside the image mask'
    $Q board 7 "$forged/forged.itb" | tail -1 | sed "s#$forged/##"
    echo
    echo '$ qemu-arm -L rootfs ./chkimg sweep forged_blobs.itb     # checkCodeImage for every hwBuildID 0..255'
    $Q sweep "$forged/forged_blobs.itb" | sed "s#$forged/##"
    echo
    echo '$ qemu-arm -L rootfs ./chkimg sweep vendor_firmware.bin   # (same sweep on the vendor image)'
    $Q sweep "$orig" | sed "s#$orig#vendor_firmware.bin#"
} > "$out" 2>&1
cat "$out"
