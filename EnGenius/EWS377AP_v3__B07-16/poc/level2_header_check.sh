#!/bin/bash
# Level-2 (qemu-user) check: run the vendor's own decoder / FIT tool from the extracted rootfs on
# the genuine image, the forged image and a damaged copy, inside a throw-away bwrap jail.
#
# usage: bash level2_header_check.sh <rootfs> <images-dir> <scratch-dir>
#   <rootfs>      extracted SquashFS tree (read-only, mounted at /rootfs in the jail)
#   <images-dir>  directory holding EWS377APv3-PoC-unsigned.bin, EWS377APv3-PoC-corrupted.bin
#   <scratch-dir> writable scratch (jail /tmp and /work)
# The vendor tool prints its verdict and rewrites the image in place (copies are used).
set -u
rootfs=$(readlink -f "$1"); images=$(readlink -f "$2"); scratch=$(readlink -f "$3")
mkdir -p "$scratch/tmp" "$scratch/work"
cp "$images/EWS377APv3-PoC-unsigned.bin" "$scratch/work/forged.bin"
cp "$images/EWS377APv3-PoC-corrupted.bin" "$scratch/work/corrupted.bin"
cp "$images/EWS377APv3-v3.9.3.2_c1.9.51.bin" "$scratch/work/genuine.bin" 2>/dev/null || true
jail() {
  bwrap --unshare-all --die-with-parent --new-session --ro-bind /usr /usr \
    --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind "$rootfs" /rootfs --bind "$scratch/tmp" /tmp --bind "$scratch/work" /work \
    --ro-bind /proc /proc --dev /dev --chdir / "$@"
}
run() {  # run <label> <image>
  echo "### $1"
  echo "\$ qemu-arm -L rootfs rootfs/bin/header -x /work/$2"
  jail qemu-arm -L /rootfs /rootfs/bin/header -x "/work/$2"; echo "[header exit status: $?]"
  printf 'first 4 bytes after header -x: '; head -c 4 "$scratch/work/$2" | od -An -tx1
  echo "\$ qemu-arm -L rootfs rootfs/usr/bin/dumpimage -l /work/$2"
  jail qemu-arm -L /rootfs /rootfs/usr/bin/dumpimage -l "/work/$2"; echo "[dumpimage -l exit status: $?]"
}
run "genuine vendor image" genuine.bin
run "attacker-built image (modified rootfs, recomputed MD5/crc32)" forged.bin
run "damaged copy of the attacker-built image (1 flipped byte, stale MD5)" corrupted.bin

# Which header fields does the decoder look at? Patch one field of the genuine image at a time.
patch() {  # patch <dst> <decimal offset> <printf escapes>
  cp "$scratch/work/genuine_ok.bin" "$scratch/work/$1"
  printf "$3" | dd of="$scratch/work/$1" bs=1 seek="$2" conv=notrunc status=none
}
cp "$images/EWS377APv3-v3.9.3.2_c1.9.51.bin" "$scratch/work/genuine_ok.bin"
echo "### single header fields of the genuine image altered (offsets: chksum 0x58, magic 0x5c, md5sum 0x28, vendor_id 0x04, filesize 0x20)"
for spec in "badsum 88 \xde\xad\xbe\xef" "badmagic 92 \x87\x65\x43\x21" \
            "badmd5 40 \x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00" \
            "badvid 4 \x00\x00\x02\x02" "badlen 34 \x01\xae\x12\x7f"; do
  set -- $spec
  patch "$1.bin" "$2" "$3"
  echo "\$ qemu-arm -L rootfs rootfs/bin/header -x /work/$1.bin"
  jail qemu-arm -L /rootfs /rootfs/bin/header -x "/work/$1.bin" 2>&1; echo "[header exit status: $?]"
  if [ -f "$scratch/work/$1.bin" ]; then echo "(image kept, $(stat -c %s "$scratch/work/$1.bin") bytes)"; else echo "(image DELETED by the tool)"; fi
done
