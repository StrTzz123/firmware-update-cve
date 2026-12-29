#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B04-10/out/commands.sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-10" || exit 1
set -euo pipefail
umask 077
B=$PWD
O=$B/out
W=$B/_work
P=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" LC_ALL=C
ulimit -c 0

R="$W/rootfs"
K="$HOME/datasets/kernels/arm_virt"
mkdir -p "$O"
[ ! -L "$O" ] && [ "$(pwd -P)" = "$HOME/lab_runs/B04-10" ] || exit 2
exec 8<"$B"
flock -n 8 || exit 3
check_vms() {
    local list
    list=$(pgrep -a qemu-system || true)
    printf 'utc=%s\n' "$(date -u +%FT%TZ)"
    printf '%s\n' "$list" | awk -v b="$B/" 'index($0,b){print;next} NF{print $1,$2,"[unrelated arguments omitted]"}'
}
sha256sum -c <<< '7e783417f4bfe4378cf8aa1d2dd62820cbf788fd87ba597e210728f6374b1923  sample.fw'
# The same steps as the original run, with fresh logs on replay.
S=$O
test ! -e "$W" && test ! -L "$W" || { echo "Existing _work, refusing to overwrite" >&2; exit 4; }
mkdir "$W"
mkdir -p "$W"/{tmp,cache,config,data}
O=$(mktemp -d "$B/out/replay-XXXXXXXX")
echo "Logs in $O"
cleanup() {
    local original_rc=$?
    trap - EXIT
    cd "$B" || exit 5
    check_vms > "$O/pgrep.after"
    if grep -Fq "$B/" "$O/pgrep.after"; then
        echo "A task VM is still active, retaining scratch files" >&2
        exit 6
    fi
    sha256sum -c "$O/sample.sha256" > "$O/hash-after.txt" || exit 7
    if [[ "$W" == "$HOME/lab_runs/B04-10/_work" ]] && [[ ! -L "$W" ]]; then
        rm -rf -- "$W"
    fi
    test ! -e "$W"
    exit "$original_rc"
}
sha256sum sample.fw > "$O/sample.sha256"
trap cleanup EXIT
check_vms > "$O/pgrep.before"
sha256sum emu_boot_probe.py > "$O/probe-tool.sha256"
cd "$W"
unzip -q "$B/sample.fw" -d package
(
 cd package
 file *; cat VERSION verinfo.ver; echo; iconv -f GB18030 -t UTF-8 matchtable.csv
 unzip -l customize.zip
) > "$O/package.txt"
unzip -q package/customize.zip -d extras
binwalk package/uimage.bin > "$O/scan.txt" 2>&1
"$P" - <<'PY'
import pathlib,zlib,struct
f=pathlib.Path('package/uimage.bin').read_bytes()
assert zlib.crc32(f[64:])==struct.unpack('>I',f[24:28])[0]
k=zlib.decompress(f[16403:],31)
pathlib.Path("Image").write_bytes(k)
PY
binwalk Image > "$O/kernel-scan.txt" 2>&1
dd if=Image of=vendor.cpio iflag=skip_bytes,count_bytes skip=4403772 count=$((14268264-4403772)) status=none
cpio -itv <vendor.cpio > "$O/initramfs.list"
mkdir rootfs
(cd rootfs; cpio -idm --no-absolute-filenames --no-preserve-owner --nonmatching dev/console <../vendor.cpio) > "$O/cpio-extract.log" 2>&1
ubireader_display_info package/program.bin > "$O/ubi.txt" 2>&1
# Initial default extraction was also saved as a diagnostic.
ubireader_extract_files -o ubi package/program.bin > "$O/ubi-extract.log" 2>&1
# Restore UBIFS rwx bits for execution without changing host ownership.
"$P" - -k -o with_modes package/program.bin > "$O/ubi-modes.log" 2>&1 <<'PY'
import os
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main
def modes(path,inode):
    p=Path(path)
    if p.is_symlink(): return
    assert p.resolve().is_relative_to(Path('with_modes').resolve())
    os.chmod(p, inode["ino"].mode & 0o777)
output._set_file_perms=modes
main()
PY
test -x with_modes/708747427/program/bin/mwareserver
rmdir rootfs/program/lib rootfs/program
mv with_modes/708747427/program rootfs/program
cd "$B"
{
 sha256sum sample.fw; unzip -l sample.fw; file _work/package/*; cat _work/package/VERSION
 echo '=== separate customization package ==='
 (cd "$W"; find extras -printf '%M %s %p %l\n' | sort -k3)
 cd "$R"
 echo '=== merged rootfs (initramfs + program UBI, dev/console supplied to guest only) ==='
 find . -printf '%M %s %p %l\n' | sort -k3
 for elf in bin/busybox program/bin/{mwareserver,daemon,comm_init,maintain,cfgtool,manuinfotool,update_http,update_move,sdk_update} program/www/cgi-bin/main.cgi; do
   echo "=== $elf ==="; file "$elf"; readelf -h "$elf"; readelf -A "$elf"; readelf -d "$elf" | grep NEEDED || :
 done
} > "$O/layout.txt" 2>&1
cd "$R"
{
 for f in etc/inittab etc/network/interfaces etc/init.d/rcS etc/init.d/S40network program/bin/init.sh program/bin/mware_init.sh program/www/mongoose_http.conf program/www/mongoose_https.conf; do
   printf '\n=== /%s (selected lines, source line numbers) ===\n' "$f"
   case "$f" in
     etc/inittab) grep -anvE '^(#|$)' "$f";;
     program/bin/init.sh) iconv -c -f GB18030 -t UTF-8 "$f" | nl -ba | sed -n '11,13p;49,81p;93,105p;283,296p;352,366p;500,503p';;
     program/bin/mware_init.sh) iconv -c -f GB18030 -t UTF-8 "$f" | nl -ba | sed -n '1,21p;46,53p;79,122p';;
     *) nl -ba "$f";;
   esac
 done
 echo
 ls -l program/lib/libsns.so program/lib/libsns_imx290.so lib/modules/3.4.35/extra/kgpio.ko
 file lib/modules/3.4.35/extra/kgpio.ko
 strings -a lib/modules/3.4.35/extra/kgpio.ko | grep '^vermagic=' || :
} > "$O/boot-path.txt"
cd "$B"
cd "$HOME/IotAgentQemu"
rc=0
"$P" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
printf 'exit=%d\n' "$rc" > "$O/boot.status"
if ! test -s "$O/boot.json" && "$P" -m json.tool "$O/boot.log" > /dev/null 2>&1; then
    cp "$O/boot.log" "$O/boot.json"
    echo 'JSON copied verbatim from stdout (early return before --json write)' >> "$O/boot.status"
fi
cd "$B"
{
 date -u; uname -srm; qemu-system-arm --version; "$P" -V; cpio --version
 sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko
 qemu-system-arm -machine help
} > "$O/environment.txt"
dd if="$W/package/uimage.bin" of="$W/zImage" bs=64 skip=1 status=none
rc=0
timeout -k 4s 20s qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -accel tcg -m 512M -smp 1 \
 -nodefaults -display none -monitor none -no-reboot -nic none -serial file:"$O/vendor-console.log" \
 -kernel "$W/zImage" -append "console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1" \
 > "$O/vendor-qemu.log" 2>&1 || rc=$?
printf 'zImage exit=%d, serial_bytes=%d\n' "$rc" "$(wc -c < "$O/vendor-console.log")" > "$O/vendor.status"
check_vms >> "$O/vendor.status"
# The runner keeps only one child VM. Each call waits for exit and reaps it.
cd "$R"
mkdir lab
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko lab/
run_arm() {
    local stage=$1 early=$2 observer=$3
    local -a entries=(program lab)
    local d="$O/$stage"
    mkdir -p "$d"
    cd "$R"
    cp "$S/$early" lab/early
    cp "$S/$observer" lab/observe
    chmod 755 lab/early lab/observe
    if [[ -f "$S/$stage/S41lab" ]]; then
        cp "$S/$stage/S41lab" etc/init.d/S41lab
        chmod 755 etc/init.d/S41lab
        entries+=(etc/init.d/S41lab)
    fi
    cat "$W/vendor.cpio" > "$W/guest.cpio"
    find "${entries[@]}" -print0 | LC_ALL=C sort -z | cpio --null -o -H newc -R 0:0 >> "$W/guest.cpio" 2> "$d/pack.log"
    cd "$B"
    "$P" "$S/run_vm.py" "$d"
    check_vms > "$d/pgrep.post"
}
run_arm 01-early 01-early/early.sh observe.sh
run_arm . early.sh observe.sh
run_arm 02-middleware early.sh 02-middleware/observe.sh
run_arm 03-sensor early.sh 03-sensor/observe.sh
run_arm 04-profile early.sh 04-profile/observe.sh
run_arm 05-driver-logs early.sh 05-driver-logs/observe.sh
"$P" "$S/summarize.py" "$O" | tee "$O/verification.txt"
sed -n '/^\[B04\] final middleware state/,/^\[B04\] kernel tail/p' "$O/05-driver-logs/console.log" > "$O/driver-errors.txt"
