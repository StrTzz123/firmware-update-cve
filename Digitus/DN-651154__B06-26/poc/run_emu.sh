#!/bin/bash
# B06-26 Digitus DN-651154 V3.0.6.1 - run the UNMODIFIED vendor flasher runos_upgrade
# (static, MIPS32r2 big-endian, sha256 6b551e8c...) under qemu-mips on forged images and
# show which ones get past every pre-flash check and reach the erase step.
#
# usage: bash run_emu.sh <extracted_rootfs> <dir_with_images> <log_dir>
#   <extracted_rootfs>/runos/bin/runos_upgrade must be the vendor binary (see unpack.py),
#   the images are produced by forge.py (plus a copy of the original as vendor.trx).
#
# Every run happens in a throw-away bubblewrap sandbox with its own user/pid/net/mount
# namespaces and NOTHING of the host inside except the three read-only inputs:
#   tmpfs / (no host /bin, /lib, /dev, /proc),  /qemu-mips            <- host qemu (static)
#   /tmp/runos_upgrade + /tmp/linux.trx                            <- vendor tool + image
#   /var/spool (lock file),  /dev/console (log file),  /dev/mtd6    <- stand-in flash device (plain file)
#   /proc/mtd                                                     <- stand-in partition table
#   PATH is empty, so system("chpasswd ...") can never start a host program.
# The stand-ins stand for the hardware that a PC does not have: /proc/mtd lists an "Image"
# partition as mtd6 and /dev/mtd6 is a plain file.  runos_upgrade opens it and sends the
# erase ioctl; a plain file cannot erase, so the run ends there (no real flash write).
set -u
rootfs=$1; imgs=$2; logdir=$3
qemu=/usr/bin/qemu-mips
tool=$rootfs/runos/bin/runos_upgrade
mkdir -p "$logdir"

# stand-in partition table (only the "Image" entry matters to runos_upgrade) and device
printf 'dev:    size   erasesize  name\nmtd6: 01000000 00040000 "Image"\n' > "$logdir/proc_mtd"
truncate -s 16M "$logdir/mtd6.bin"

sandbox() {   # sandbox <image> <qemu args...>  (stdout/stderr on a pseudo terminal)
    local img=$1; shift
    : > "$logdir/console.log"
    local cmd=(bwrap --unshare-all --die-with-parent --new-session
        --tmpfs / --ro-bind "$qemu" /qemu-mips
        --tmpfs /tmp --tmpfs /var --dir /var/spool --tmpfs /etc
        --dir /dev --bind "$logdir/mtd6.bin" /dev/mtd6 --bind "$logdir/console.log" /dev/console
        --ro-bind "$logdir/proc_mtd" /proc/mtd
        --chdir /tmp --setenv PATH /no-such-dir --setenv HOME /tmp
        --ro-bind "$tool" /tmp/runos_upgrade --ro-bind "$img" /tmp/linux.trx
        -- /qemu-mips "$@" /tmp/runos_upgrade /tmp/linux.trx)
    # `script` gives the guest a tty, so the tool's stdout is line-buffered and its last
    # printf() is not lost when the vendor error path dies (see README).
    script -qec "$(printf '%q ' "${cmd[@]}")" /dev/null < /dev/null | tr -d '\r'
    return "${PIPESTATUS[0]}"
}

run() {   # run <label> <image>
    echo "################################################################"
    echo "# $1"
    echo "# image   : $(basename "$2")  ($(stat -c %s "$2") bytes, sha256 $(sha256sum "$2" | cut -c1-16)...)"
    echo "# sandbox : bwrap --unshare-all --tmpfs / ; only qemu, the vendor tool and the image are bound in;"
    echo "#           /dev/console, /dev/mtd6 and /proc/mtd are stand-in files; PATH is empty"
    echo "# command : script -qec \"bwrap ... /qemu-mips /tmp/runos_upgrade /tmp/linux.trx\" /dev/null   (tty for stdout)"
    echo "#----------------------------------------------------------------"
    sandbox "$2" 2>&1
    local rc=$?
    echo "# exit status: $rc   (stdout/stderr above; log written by the vendor tool to /dev/console below)"
    cat "$logdir/console.log"
    echo
}

{
    echo "date   : $(date -Is)"
    echo "host   : $(uname -srm)   $($qemu --version | head -1)"
    echo "tool   : $(file -b "$tool" | cut -d, -f1-5)"
    echo "         sha256 $(sha256sum "$tool" | cut -d' ' -f1)"
    echo "stand-in /proc/mtd: $(tr '\n' '|' < "$logdir/proc_mtd")"
    echo
    run "1. vendor image, untouched (reference)" "$imgs/vendor.trx"
    run "2. ATTACKER IMAGE built from scratch by forge.py (PoC)" "$imgs/attacker-image.trx"
    run "3. ATTACKER IMAGE with a foreign model name (model gate skipped: no NVRAM)" "$imgs/attacker-image-othermodel.trx"
    run "4. negative control: vendor image, one payload byte flipped, CRC not restamped" "$imgs/vendor-corrupted.trx"
    run "5. negative control: valid CRC but only 1 MiB (below the 0x200040 floor)" "$imgs/attacker-image-small.trx"
} | tee "$logdir/emu_user_log.txt"

# syscall trace of the PoC run (same sandbox): shows the checks that were done on the
# attacker image and the MEMERASE ioctl sent to the stand-in device.
sandbox "$imgs/attacker-image.trx" -strace > "$logdir/emu_user_strace.txt" 2>&1
echo
echo "strace of the PoC run: $(wc -l < "$logdir/emu_user_strace.txt") lines -> $logdir/emu_user_strace.txt"
echo "console log of that run:"; cat "$logdir/console.log"
echo "date   : $(date -Is)"
# keep the text evidence only (the stand-in device and the last console copy are scratch)
rm -f "$logdir/mtd6.bin" "$logdir/console.log"
