#!/bin/bash
# run_case.sh <jail> <xh> <firmware-image> <case-out-dir>
# Runs the VENDOR updater (unmodified /usr/local/modules/usrsbin/upload_firmware, ARM EABI5) under
# qemu-arm inside a bubblewrap jail, as uid 0, exactly as the web UI / script/fw_upgrade do:
#     upload_firmware -D -n firmware      (-D = vendor debug log, -n = verify /usr/local/upload/firmware)
# /usr/local/upload is a tmpfs as on the device (upload_firmware -c). The image is copied into it from
# a read-only bind because the vendor loader's __lxstat() fails on files kept on the host CephFS ("can not find firmware").
# The jail has no /dev/mtd*, so the flash step (flash_eraseall / nandwrite) can never write anything.
set -uo pipefail
J=$1 XH=$2 IMG=$3 OUT=$4
rm -rf "${OUT:?}"; mkdir -p "$OUT/ev"
sha256sum "$IMG" | cut -c1-64 > "$OUT/image.sha256"
timeout ${TMO:-170} bwrap --unshare-all --die-with-parent --uid 0 --gid 0 \
  --ro-bind "$J" / --ro-bind /proc /proc --dev /dev \
  --tmpfs /tmp --tmpfs /var/tmp --tmpfs /run --tmpfs /usr/local/upload \
  --bind "$OUT/ev" /ev --ro-bind "$IMG" /image.bin \
  --ro-bind /usr/bin/qemu-arm /tmp/qemu-arm --ro-bind "$XH" /xh \
  --setenv PATH /poc/bin:/usr/local/bin:/usr/local/sbin:/bin:/usr/bin:/sbin:/usr/sbin \
  --chdir / \
  /tmp/qemu-arm -L / -E LD_LIBRARY_PATH=/usr/local/modules/usrlib:/usr/local/modules/lib \
  -E HOME=/root /bin/busybox sh -c '
    cd / || exit 9
    busybox cp /image.bin /usr/local/upload/firmware || exit 10
    echo "## image: $(busybox ls -la /usr/local/upload/firmware)"
    echo "## command: upload_firmware -D -n firmware   (uid=$(busybox id), $(uname -m) user mode = qemu-arm)"
    # watcher: the accepted case never returns without NAND (post-flash read-back loop), so snapshot the
    # staged files as soon as the last one (default.tar.gz) has been written
    ( while :; do if { [ -e /usr/local/upload/default.tar.gz ] || [ -e /tmp/default.tar.gz ]; } && [ ! -e /ev/after/.done ]; then \
          busybox mkdir -p /ev/after; busybox cp /usr/local/upload/* /ev/after/ 2>/dev/null; busybox touch /ev/after/.done; fi; busybox sleep 1; done ) &
    upload_firmware -D -n firmware; echo "## exit code: $?"
    echo "## /usr/local/upload after the run:"; busybox ls -la /usr/local/upload
    echo "## /tmp after the run:"; busybox ls -la /tmp | busybox grep -v "^d"
    busybox sleep 3
    [ -e /ev/after/.done ] || { busybox mkdir -p /ev/after; busybox cp /usr/local/upload/* /ev/after/ 2>/dev/null; }
    [ -e /tmp/poc.sh ] && { echo "## /tmp/poc.sh (extracted from the image):"; busybox cat /tmp/poc.sh; busybox cp /tmp/poc.sh /ev/poc.sh.extracted; }
    [ -e /tmp/uP.bin ] && busybox cp /tmp/uP.bin /ev/uP.bin.extracted
    echo "## exec hand-offs (first 16, without the nanddump read-back loop and the watcher):"; busybox grep -v -E "nanddump|\\[sleep\\]" /ev/xh.log | busybox head -16
    [ -e /tmp/default.tar.gz ] && echo "## /tmp/default.tar.gz present (mv by the vendor updater worked)"
    true' > "$OUT/run.log" 2>&1
echo "bwrap exit: $?" >> "$OUT/run.log"
ls "$OUT/run.log" >/dev/null && echo "run_case done: $OUT"
