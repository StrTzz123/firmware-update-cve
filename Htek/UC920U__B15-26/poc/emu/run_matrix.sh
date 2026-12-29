#!/usr/bin/env bash
# B15-26: run the vendor ROM gate (qemu-arm, entry-patch copy of /usr/bin/voip) on the four
# test containers and print one transcript.
#
#   run_matrix.sh <rootfs> <voip_harness> <vendor_rom> <poc_dir>
#
# <poc_dir> holds tampered.rom, tampered_sumfix.rom, forged.rom (see ../build_poc.sh).
# Every container must produce a verdict (exit 0 = accepted, 1 = rejected); the script
# exits 1 if any run ended with a harness error.
set -u
rootfs=$1; harness=$2; vendor=$3; dir=$4
here=$(cd "$(dirname "$0")" && pwd)
py=$HOME/.conda/envs/iotverify/bin/python
errors=0
for f in "$vendor" "$dir/tampered.rom" "$dir/tampered_sumfix.rom" "$dir/forged.rom"; do
    n=$(basename "$f")
    echo "################ [$n] romtool.py inspect"
    "$py" -I "$here/romtool.py" inspect "$f" | command grep -E '^(file|length|addsum16|md5|gate)'
    echo "################ [$n] run_gate.sh rootfs voip_harness $n    # qemu-arm -L rootfs voip_harness /mnt/rom.bin"
    "$here/run_gate.sh" "$rootfs" "$harness" "$f" 2>&1
    rc=$?
    echo "exit status: $rc"
    case "$rc" in 0|1) ;; *) echo "HARNESS ERROR for $n"; errors=$((errors + 1)) ;; esac
    echo
done
exit $((errors > 0 ? 1 : 0))
