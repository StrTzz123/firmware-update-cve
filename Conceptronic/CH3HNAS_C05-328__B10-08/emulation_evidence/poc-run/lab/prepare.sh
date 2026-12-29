#!/bin/bash
set -eu
source "$(dirname "$(readlink -f "$0")")/env.sh"
mkdir -p _work/{tmp,cache,unpack,parts,rootfs}
sha256sum sample.fw >"$O"/sample.before.sha256
7z l sample.fw >"$O"/archive.txt
7z x -y -o_work/unpack sample.fw >"$O"/extract.log 2>&1
tar tvf "$F" >"$O"/tar.txt
tar --no-same-owner -xf "$F" -C _work/parts
HOME="$W" binwalk "$F" >"$O"/binwalk.txt
for p in _work/parts/*.bin; do echo "$p"; HOME="$W" binwalk "$p"; done >"$O"/parts.txt
gzip -dc _work/parts/bootfs.bin >_work/boot.img
unsquashfs -s _work/parts/filesystem.bin >"$O"/unsquashfs.log 2>&1 || :
debugfs -R 'rdump / _work/rootfs' _work/boot.img >"$O"/bootfs_extract.log 2>&1
7z x -y -o_work/usr _work/parts/filesystem.bin >"$O"/usr_extract.log 2>&1
7z l -slt _work/parts/filesystem.bin >"$O"/squashfs.list
7z l -slt _work/boot.img >"$O"/ext2.list
bash out/layout.sh
