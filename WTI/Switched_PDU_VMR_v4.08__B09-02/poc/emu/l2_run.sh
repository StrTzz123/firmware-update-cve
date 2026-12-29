#!/bin/bash
# B09-02 PoC, Level 2 (qemu-arm user mode), step 2: run the vendor checker inside the jail.
#   usage: bash l2_run.sh <work_dir> <name>=<image>[:<WTI.unit variant file>] ...
# One run = one private user + mount + pid + net namespace (uid 0 mapped to the invoking user),
# tmpfs on /tmp, /proc bind-mounted; nothing persists.  Output: <work_dir>/l2/out/<B09_TAG>.txt
W="$1"; shift; L="$W/l2"; J="$L/jail"; S="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$J/emu/unit"
args=(); tag=""
for c in "$@"; do
    name=${c%%=*}; rest=${c#*=}; img=${rest%%:*}; unit=${rest#*:}; [ "$unit" = "$rest" ] && unit=stock
    /bin/cp -f "$img" "$J/emu/img/$name.img"
    if [ "$unit" != stock ]; then [ -f "$unit" ] || [ ! -f "$S/../unit/$unit" ] || unit="$S/../unit/$unit"; /bin/cp -f "$unit" "$J/emu/unit/$(basename "$unit")" || exit 1; fi
    args+=("$name:$(basename "$unit")")
done
tag="${B09_TAG:-cases-$(date +%H%M%S)}"
timeout -k 5 900 unshare --user --map-root-user --mount --propagation private --pid --fork --kill-child --net \
  bash -c '
    J="$1"; shift
    mount --rbind /proc "$J/proc"
    mount -t tmpfs tmpfs "$J/tmp"
    mkdir -p "$J/tmp/ramdisk1"
    exec chroot "$J" /bin/sh /emu/case.sh "$@"
  ' _ "$J" "${args[@]}" > "$L/out/$tag.txt" 2>&1
rc=$?
echo "# jail exit status: $rc" >> "$L/out/$tag.txt"
echo "-> $L/out/$tag.txt (rc=$rc, $(wc -l < "$L/out/$tag.txt") lines)"
