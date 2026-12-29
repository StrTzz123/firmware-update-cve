#!/bin/bash
# Run the vendor /bin/netflash code under qemu-arm inside a bubblewrap jail.
#
# Jail:
#   - vendor rootfs read-only as "/"          -> guest execve/system() only ever sees vendor files
#   - fresh minimal /dev (null/zero/...)      -> no real MTD or flash device exists
#   - own PID namespace, no /proc, PATH empty -> netflash's "kill tasks" step finds nothing
#   - scratch dir bound at /mnt (cwd)
# The binary run is <SCRATCH>/netflash: a byte-identical copy of /bin/netflash except for a
# 10-byte DT_NEEDED string (libdl.so.0 -> /mnt/mf.so), so that the little MTD fake
# (mtdfake.so, see mtdfake.c) is loaded first and answers open/stat/MEMGETINFO for
# /dev/flash/* with the regular file <SCRATCH>/fakeflash.bin.  The fake refuses every
# erase/lock ioctl, so nothing is ever written even without "-t".
#
# usage: nf_jail.sh ROOTFS SCRATCH [NAME=VALUE ...] [--stdin FILE] -- NETFLASH_ARGS...
#        (stdout is a pseudo-terminal: netflash silences itself on a pipe)
set -u
ROOTFS=$1; SCRATCH=$2; shift 2
ENVS=(); STDIN=()
while [ $# -gt 0 ] && [ "$1" != "--" ]; do
    if [ "$1" = "--stdin" ]; then STDIN=(--stdin "$2"); shift 2; continue; fi
    ENVS+=(--setenv "${1%%=*}" "${1#*=}"); shift
done
shift
HERE=$(cd "$(dirname "$0")" && pwd)
exec python3 -I "$HERE/pty_run.py" "${STDIN[@]}" \
     bwrap --unshare-pid --ro-bind "$ROOTFS" / --dev /dev \
     --ro-bind /usr/bin/qemu-arm /dev/shm/qemu-arm \
     --bind "$SCRATCH" /mnt --chdir /mnt "${ENVS[@]}" --setenv PATH /nonexistent \
     -- /dev/shm/qemu-arm /mnt/netflash "$@"
