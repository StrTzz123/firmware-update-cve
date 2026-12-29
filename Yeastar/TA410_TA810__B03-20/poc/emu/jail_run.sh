#!/bin/bash
# B03-20 PoC, Level 2 (qemu-arm user mode), step 2: hand one update image to the unmodified vendor
# upgrader inside the jail.   usage: jail_run.sh <work_dir> <official|poc|poc_wrongpw|poc_stalemd5>
# Writes <work_dir>/l2/out/<image>.txt (combined guest output + exit status).  One run = one private
# user + mount + pid + net namespace (uid 0 mapped to the invoking user); nothing persists.
W="$1"; img="$2"; L="$W/l2"; R="$L/jail"; S="$(cd "$(dirname "$0")" && pwd)"
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
rm -rf "$L/out/$img"
timeout -k 5 420 unshare --user --map-root-user --mount --propagation private --pid --fork --kill-child --net \
  bash "$S/jail_inner.sh" "$R" "$img" > "$L/out/$img.txt" 2>&1
rc=$?
echo "# exit status of the jail (firmware_detect chain): $rc" >> "$L/out/$img.txt"
echo "$img -> $L/out/$img.txt (rc=$rc, $(wc -l < "$L/out/$img.txt") lines)"
