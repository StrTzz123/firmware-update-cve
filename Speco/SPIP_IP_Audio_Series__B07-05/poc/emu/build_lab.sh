#!/usr/bin/env bash
# Rebuild the emulation lab directory from the vendor zip and three Debian armel packages.
# usage: build_lab.sh <SPIP-V3.5.0-...-app.zip> <debs_dir> <lab_dir>
#   debs_dir: the armel .deb files kept in ../../emulation_evidence/support (libc6, libgcc-s1, libstdc++6,
#             busybox, strace).  Needs: python3, jefferson (~/.conda/envs/iotverify/bin), dpkg-deb, clang, ld.lld.
# Produces in <lab_dir>: orig-app.bin, app.jffs2, rootfs/ (JFFS2 content = /app partition),
#   sysroot/lib/ (Debian armel glibc + compat object installed as libc.so.0, ld-uClibc.so.0 -> ld-linux.so.3),
#   labshim.so (popen()/system() logger for the qemu-user run), labflash.so (flash0 ioctl answers for the guest).
set -euo pipefail
FW=$(readlink -f "$1"); DEBS=$(readlink -f "$2"); LAB=$(readlink -f "$3"); HERE=$(dirname "$(readlink -f "$0")")
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$LAB/sysroot/lib" "$LAB/pkg" "$LAB/out"
rm -rf "$LAB/rootfs" "$LAB/tmp-cc"
python3 -I - "$FW" "$LAB" <<'PY'
import sys, zipfile, pathlib, struct
lab = pathlib.Path(sys.argv[2])
with zipfile.ZipFile(sys.argv[1]) as z:
    bins = [i for i in z.infolist() if i.filename.endswith('.bin')]
    assert len(bins) == 1, bins
    (lab / 'orig-app.bin').write_bytes(z.read(bins[0]))
img = (lab / 'orig-app.bin').read_bytes()
flags, off, addr, size = struct.unpack('>IIII', img[12:28])
assert img[:4] == b'DVFW' and img[off:off + 2] == b'\x85\x19' and off + size == len(img)
(lab / 'app.jffs2').write_bytes(img[off:off + size])
PY
jefferson -d "$LAB/rootfs" "$LAB/app.jffs2" > "$LAB/jefferson.log" 2>&1
for d in "$DEBS"/libc6_*.deb "$DEBS"/libgcc-s1_*.deb "$DEBS"/libstdc++6_*.deb; do dpkg-deb -x "$d" "$LAB/pkg"; done
L="$LAB/sysroot/lib"
cp -a "$LAB/pkg"/lib/arm-linux-gnueabi/{ld-linux.so.3,libc.so.6,libm.so.6,libdl.so.2,libpthread.so.0,libgcc_s.so.1,libresolv.so.2,librt.so.1,libnss_files.so.2,libnss_dns.so.2} "$L/"
cp -a "$LAB/pkg"/usr/lib/arm-linux-gnueabi/libstdc++.so.6* "$L/"
ln -sf ld-linux.so.3 "$L/ld-uClibc.so.0"; ln -sf libm.so.6 "$L/libm.so.0"; ln -sf libdl.so.2 "$L/libdl.so.0"
T="$LAB/tmp-cc"; mkdir -p "$T"
clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -c "$HERE/compat.c" -o "$T/compat.o" 2>/dev/null
ld.lld -m armelf_linux_eabi -shared -soname libc.so.0 -o "$L/libc.so.0" "$T/compat.o" "$L/libc.so.6" "$L/libresolv.so.2"
clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -c "$HERE/labshim.c" -o "$T/labshim.o" 2>/dev/null
ld.lld -m armelf_linux_eabi -shared -o "$LAB/labshim.so" "$T/labshim.o" "$L/libc.so.6"
clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -DLAB_NO_SHELL -c "$HERE/labshim.c" -o "$T/labflash.o" 2>/dev/null
ld.lld -m armelf_linux_eabi -shared -o "$LAB/labflash.so" "$T/labflash.o" "$L/libc.so.6"
rm -rf "$T" "$LAB/pkg"
echo "lab ready: $LAB ($(find "$LAB/rootfs" -type f | wc -l) files in rootfs)"
