#!/usr/bin/env bash
# B15-26: run the vendor ROM gate (UpgradeImpl_CheckRomFile, unmodified code inside the
# entry-patch copy voip_harness) under qemu-arm on one ROM file.
#
#   run_gate.sh <rootfs> <voip_harness> <rom_file>
#
# prints the vendor log lines and "UpgradeImpl_CheckRomFile ret=0x........"; exit status
#   0  the vendor code accepted the file      (its own line "ret=0x00000000")
#   1  the vendor code rejected it            (its own line "ret=0xfffffffe")
#   2  the copy is not the entry-patch harness (refuses to launch the real daemon)
#   3  harness error (file missing, sandbox or qemu failed, no verdict line)
# Paths may be relative; they are made absolute because the sandbox starts in /tmp.
# The ROM is copied into a private tmpfs because stat() of the ARM glibc in the
# firmware fails with EOVERFLOW on the CephFS home (inode numbers > 32 bit).
set -u
abspath() { case "$1" in /*) printf '%s\n' "$1" ;; *) printf '%s/%s\n' "$(pwd)" "$1" ;; esac; }
rootfs=$(abspath "$1"); harness=$(abspath "$2"); rom=$(abspath "$3")
# guard: never launch the real daemon by accident - the copy must start at the stub
entry=$(readelf -h "$harness" 2>/dev/null | sed -n 's/^  Entry point address:  *//p')
if [ "$entry" != "0x7524e8" ]; then
    echo "run_gate.sh: $harness is not the entry-patch copy (entry $entry)" >&2; exit 2
fi
[ -f "$rom" ] || { echo "run_gate.sh: ROM file $rom not found" >&2; exit 3; }
out=$(bwrap --unshare-net --die-with-parent --new-session \
     --dev /dev --proc /proc --ro-bind / / --tmpfs /mnt --chdir /tmp \
     -- sh -c 'cp -- "$1" /mnt/rom.bin || exit 3; exec qemu-arm -L "$2" "$3" /mnt/rom.bin' \
     -- "$rom" "$rootfs" "$harness" 2>&1)
rc=$?
printf '%s\n' "$out"
case "$out" in
    *"UpgradeImpl_CheckRomFile ret=0x00000000"*) exit 0 ;;
    *"UpgradeImpl_CheckRomFile ret=0xfffffffe"*) exit 1 ;;
    *) echo "run_gate.sh: no verdict for $rom (bwrap/qemu exit $rc)" >&2; exit 3 ;;
esac
