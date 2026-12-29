#!/bin/bash
# B09-24 (Orion Networks A26, NOS 7.0.3.5(R0203.0032)) - Level-2 emulation of the vendor firmware-image gate.
#   1. compile the driver for MIPS32 BE and link it into a SCRATCH COPY of the vendor `nos` (make_drv.py)
#   2. run the vendor fsFileValidCheck() / fsImplWrite() code under qemu-mips with the firmware's own glibc,
#      inside a bwrap jail (no network, file system read-only), on the original and on forged images.
# usage: run_l2.sh <report_dir> <unpacked_dir> <img_dir> <out_dir>
#   <unpacked_dir> : contains nos.img (from the zip), nos (rootfs/nos.lzma, decompressed) and rootfs/ (initramfs)
#   <img_dir>      : nos.img, nos_forged.img, nos_forged_stalecrc.img, nos_forged_badmagic.img
#                    (forge_nos_img.py <nos.img> <out> [--stale-crc | --break-magic])
set -u
R=$1; U=$2; I=$3; O=$4
mkdir -p "$O/img"; cd "$R" || exit 2
CC="clang --target=mips-linux-gnu -march=mips2 -mabi=32 -mbig-endian -mno-abicalls -fno-pic -G0 -Os -fno-stack-protector -fno-builtin -fomit-frame-pointer"
$CC -Wall -c poc/emu/drv.c -o "$O/drv.o" || { echo "clang failed"; exit 3; }
${PYTHON:-python3} -I poc/emu/make_drv.py "$U/nos" "$O/drv.o" "$O/nos_drv" || exit 4
chmod 755 "$O/nos_drv"            # qemu-user refuses ELF files without an execute bit (ENOEXEC)
cp "$U/nos.img" "$I/nos_forged.img" "$I/nos_forged_stalecrc.img" "$I/nos_forged_badmagic.img" "$O/img/"
JAIL="bwrap --unshare-user --unshare-net --unshare-ipc --unshare-uts --die-with-parent --new-session --ro-bind / / --dev /dev --tmpfs /tmp --ro-bind $O $O --chdir $O"
Q="/usr/bin/qemu-mips -L $U/rootfs $O/nos_drv"
IMGS="img/nos.img img/nos_forged.img img/nos_forged_stalecrc.img img/nos_forged_badmagic.img"
run() {   # run <logfile> <qemu args...>   (a pty makes the vendor's printf() line buffered)
    local log=$1; shift
    script -qec "$JAIL -- $Q $*" /dev/null 2>&1 | tr -d '\r' | sed "s#$U/##g; s#$O/##g" > "$log"
    echo "qemu-mips $*: exit ${PIPESTATUS[0]}, $(grep -c . "$log") output lines -> ${log#$R/}"
}
{ echo "\$ qemu-mips -L rootfs nos_drv $IMGS"; run "$O/l2_gate.part" "$IMGS"; cat "$O/l2_gate.part"; } > "$O/l2_gate.txt"
: > "$O/l2_impl.txt"
for f in nos.img nos_forged.img nos_forged_badmagic.img; do
    echo "\$ qemu-mips -L rootfs nos_drv --impl img/$f" >> "$O/l2_impl.txt"
    run "$O/l2_impl_$f.part" "--impl img/$f"
    cat "$O/l2_impl_$f.part" >> "$O/l2_impl.txt"; echo >> "$O/l2_impl.txt"
done
echo "logs: $O/l2_gate.txt $O/l2_impl.txt"
