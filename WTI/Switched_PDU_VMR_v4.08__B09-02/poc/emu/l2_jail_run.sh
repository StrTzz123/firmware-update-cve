#!/bin/bash
# B09-02 PoC, Level 2 (qemu-arm user mode): run one lab script inside the jail built by l2_jail_build.sh.
#   usage: bash l2_jail_run.sh <work_dir> <in-jail script> <out name> [timeout_s]
# The script and the files next to it are copied to <jail>/emu/<out name>/ first.  One run = one private
# user + mount + pid + net namespace (uid 0 mapped to the invoking user), tmpfs on /tmp (so nothing a
# case writes survives the run), /proc bind-mounted.  Output: <work_dir>/l2/out/<out name>.txt
set -u
W="$1"; SCRIPT="$2"; NAME="$3"; T="${4:-300}"
L="$W/l2"; J="$L/jail"
D="$J/emu/$NAME"; rm -rf "$D"; mkdir -p "$D" "$L/out"
/bin/cp -f "$SCRIPT" "$D/lab.sh"; chmod 755 "$D/lab.sh"
for f in "$(dirname "$SCRIPT")"/l2_files/*; do [ -e "$f" ] && /bin/cp -f "$f" "$D/"; done
echo "# $(date '+%F %T %z')  jail=$J  script=$(basename "$SCRIPT")" > "$L/out/$NAME.txt"
timeout -k 5 "$T" unshare --user --map-root-user --mount --propagation private --pid --fork --kill-child --net \
    bash -c '
    J="$1"
    mount --rbind /proc "$J/proc"
    mount -t tmpfs tmpfs "$J/tmp"
    mkdir -p "$J/tmp/ramdisk1"
    exec chroot "$J" /bin/sh "/emu/$2/lab.sh" "$2"
  ' _ "$J" "$NAME" >> "$L/out/$NAME.txt" 2>&1
rc=$?
echo "# jail exit status: $rc" >> "$L/out/$NAME.txt"
echo "-> $L/out/$NAME.txt (rc=$rc, $(wc -l < "$L/out/$NAME.txt") lines)"
