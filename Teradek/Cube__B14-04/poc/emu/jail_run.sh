#!/bin/bash
# B14-04 PoC, Level 2 (qemu-arm user mode), step 2: hand one image to the unmodified vendor updater inside the jail.
#   usage: jail_run.sh <work> <official|attack|tampered>
# Writes <work>/l2/<image>.out (stdout), <work>/l2/<image>.err (stderr) and <work>/l2/<image>.rc (exit status).
W="$1"; img="$2"; L="$W/l2"; R="$L/jail"; S="$(cd "$(dirname "$0")" && pwd)"
timeout -k 5 300 unshare --user --map-root-user --mount --propagation private --pid --fork --kill-child --net \
  bash "$S/jail_inner.sh" "$R" "$img" > "$L/$img.out" 2> "$L/$img.err"
echo "$?" > "$L/$img.rc"
