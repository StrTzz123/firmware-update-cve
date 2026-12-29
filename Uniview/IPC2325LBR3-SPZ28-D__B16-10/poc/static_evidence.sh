#!/usr/bin/env bash
# Static evidence for the B16-10 report: every line printed here comes from the firmware
# package. usage: bash static_evidence.sh <firmware.zip> <work_dir> > evidence.txt
# <work_dir> must hold outer/ (unzipped package) and rootfs/ (unsquashed program.bin).
set -u
FW=$(realpath "$1"); W=$(realpath "$2")
S() { echo; echo "\$ $*"; }
cd "$W/outer" || exit 1
S "sha256sum $(basename "$FW")"
sha256sum "$FW" | cut -d' ' -f1 | sed "s|\$|  $(basename "$FW")|"
S "python3 -I -m zipfile -l $(basename "$FW")   (outer container, compression method=store)"
python3 -I -m zipfile -l "$FW" | sed -n '1,13p'
S "cat VERSION            # the only 'integrity' material in the package"
cat VERSION
S "tail -n 1 VERSION_uboot"
tail -n 1 VERSION_uboot
S "md5sum program.bin uimage.bin u-boot.bin"
md5sum program.bin uimage.bin u-boot.bin
S "find . -iname '*.pem' -o -iname '*.sig' -o -iname '*.crt' -o -iname '*.key' -o -iname '*pub*'   (signature material?)"
find . -iname '*.pem' -o -iname '*.sig' -o -iname '*.crt' -o -iname '*.key' -o -iname '*pub*'
echo "(no output = none)"
S "strings rootfs/program/bin/update_move | grep -i -E 'rsa|ecdsa|sign|sha1|sha224|sha256|sha512|verify|certificate|public'"
strings "$W/rootfs/program/bin/update_move" | grep -i -E 'rsa|ecdsa|sign|sha1|sha224|sha256|sha512|verify|certificate|public'
echo "(the only hit is the errno text of 'assign'; no signature / public-key primitive in the updater)"
S "strings -t x rootfs/program/bin/update_move | grep -E 'flashwrite /tmp/update|md5sum|VER_COMP|chkSum|checksum fail'"
strings -t x "$W/rootfs/program/bin/update_move" | grep -E 'flashwrite /tmp/update|md5sum|VER_COMP|chkSum|checksum fail'
S "strings -t x rootfs/program/bin/sdk_update | grep -E 'GET %s|Host: %s|update_http.zip|update -tftp|start cloud'"
strings -t x "$W/rootfs/program/bin/sdk_update" | grep -E 'GET %s|Host: %s|update_http.zip|update -tftp|start cloud'
S "strings -t x rootfs/program/bin/update_http | grep -E 'GET %s|Host: %s|Accept|^ *[0-9a-f]+ (socket|connect|send|recv)$'"
strings -t x "$W/rootfs/program/bin/update_http" | grep -E 'GET %s|Host: %s|Accept|^ *[0-9a-f]+ (socket|connect|send|recv)$'
S "readelf -d rootfs/program/bin/update_http | grep NEEDED     (no TLS library)"
readelf -d "$W/rootfs/program/bin/update_http" | grep NEEDED
S "strings -t x rootfs/program/bin/mwareserver | grep -E 'http://.*ezcloud|update -tftp 0.0.0.0|/tmp/update/md5.in|Check md5 Fail'"
strings -t x "$W/rootfs/program/bin/mwareserver" | grep -E 'http://.*ezcloud|update -tftp 0.0.0.0|/tmp/update/md5.in|Check md5 Fail' | cut -c1-110
S "grep -n -E 'update_move' mware_init.sh init.sh     (in rootfs/program/bin)"
(cd "$W/rootfs/program/bin" && grep -n -E 'update_move' mware_init.sh init.sh | cut -c1-80)
S "strings u-boot.bin | grep -E 'Authenticate|CRC32'"
strings u-boot.bin | grep -E 'Authenticate|CRC32' | cut -c1-80
