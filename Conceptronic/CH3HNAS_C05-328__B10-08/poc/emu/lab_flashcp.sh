#!/bin/sh
# B10-08 lab stand-in for the vendor flash writer (/bin/flashcp), used only inside the emulated guest.
# The QEMU virt machine has no NOR flash mapped as MTD, so the vendor binary cannot open /dev/mtdN here.
# The vendor binary is still executed first (kept as flashcp.real) and its exit status is reported;
# only when it fails is a successful write emulated, so that setup.cgi reaches its "-finish-" branch.
echo "[lab flashcp stand-in] called as: $0 $*"
echo "[lab flashcp stand-in] caller identity: $(/bin/grep -E '^(Uid|Gid):' /proc/self/status | /bin/tr '\n' ' ')"
echo "[lab flashcp stand-in] source file md5: $(/bin/md5sum "$1" 2>&1)"
echo "[lab flashcp stand-in] source size: $(/bin/ls -l "$1" | /bin/awk '{print $5}') bytes; target $2: $(/bin/ls "$2" 2>&1)"
/lab/payload/bin/flashcp.real "$@" 2>&1
rc=$?
echo "[lab flashcp stand-in] vendor flashcp exit status: $rc"
if [ $rc -eq 0 ]; then
	exit 0
fi
echo "[lab flashcp stand-in] emulating a successful write (lab only: no MTD device in this VM)"
exit 0
