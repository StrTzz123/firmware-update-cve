#!/usr/bin/env bash
# Run on Tsinghua. --app-only skips the harness and intermediate trials.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-18"
export BASE="$PWD" OUT="$PWD/out" W="$PWD/_work" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_STATE_HOME="$W/state" 
export PY="$HOME/.conda/envs/iotverify/bin/python" HQ="$HOME/IotAgentQemu"
umask 077
export GOCACHE="$W/gocache" GOPATH="$W/go" GOTMPDIR="$TMPDIR" GOMAXPROCS=4 GOTOOLCHAIN=local 
export ROOT="$W/rootfs" ARM="$HOME/datasets/kernels/arm_virt" 

mode=${1:---all}
case "$mode" in --all|--app-only) ;; *) echo "Usage: bash out/commands.sh [--all|--app-only]" >&2; exit 2 ;; esac
src="$BASE/out"
# mkdir also prevents a second concurrent invocation using this workspace.
mkdir "$W"
OUT=$(mktemp -d "$src/replay-XXXXXXXX")
export OUT
printf 'Results: %s\n' "$OUT"
finish_run() {
    cd "$BASE"
    # Avoid recording paths from unrelated workloads on the shared server.
    pgrep -a qemu-system | grep -F "$BASE/" > "$OUT/pgrep-final.txt" || :
    if [[ -s "$OUT/pgrep-final.txt" ]]; then
        echo "An emulator still references this workspace" >&2
        exit 1
    fi
    if [[ "$W" == "$HOME/lab_runs/B16-18/_work" ]]; then rm -rf -- "$W"; fi
    sha256sum -c "$OUT/original.sha256" > "$OUT/hashcheck.txt"
}
trap finish_run EXIT
cp "$src"/{original.sha256,lab-init.sh,observe.sh,observe-normal.sh,observe-common.sh,observe-extended.sh,run_vm.py} "$OUT/"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME"
sha256sum -c "$OUT/original.sha256"
binwalk sample.fw > "$OUT/binwalk.txt" 2>&1
for pair in customer:5279132 app:7797284; do
    unsquashfs -processors 2 -no-progress -offset "${pair#*:}" -d "$W/${pair%:*}" sample.fw > "$OUT/extract-${pair%:*}.log" 2>&1
done
"$PY" - <<'PY'
from pathlib import Path
import lzma,zlib
b=Path('sample.fw').read_bytes()[448:448+5278684]
k=lzma.decompress(b)
Path('_work/kernel.bin').write_bytes(k)
d=zlib.decompressobj(31)
a=d.decompress(k[3360900:])
assert a.startswith(b'070701') and d.eof
Path('_work/base.cpio').write_bytes(a)
PY
cpio -itv --quiet < "$W/base.cpio" > "$OUT/initramfs-list.txt"
mkdir "$ROOT"
(cd "$ROOT" && cpio -idm --no-absolute-filenames --no-preserve-owner --nonmatching dev/console < ../base.cpio) > "$OUT/extract-base.log" 2>&1
mv -T "$W/customer" "$ROOT/customer"
mv -T "$W/app" "$ROOT/app"
{
    date -Is
    sha256sum sample.fw
    file sample.fw
    cat "$OUT/binwalk.txt"
    echo "uImage payload @448 (XZ) -> kernel.bin -> gzip @3360900 -> base.cpio (dev/console only in archive)"
    grep -ao 'Linux version [^[:cntrl:]]*' "$W/kernel.bin" | head -1
    echo "SquashFS @5279132 -> /customer, @7797284 -> /app per /etc/init.d/sigmastar_init.sh"
    cd "$ROOT"
    cat customer/buildprop.txt
    ls -l sbin/init usr/sbin/httpd lib/ld-uClibc.so.0
    for exe in bin/busybox app/bin/XGUI bin/xprop_srv bin/post webroot/cgi-bin/*; do
        echo "=== /$exe ==="
        file "$exe"
        readelf -h "$exe"
        readelf -A "$exe"
        readelf -d "$exe" | grep NEEDED || :
    done
    echo '=== Unpacked file list (mode, bytes, path, link target) ==='
    find . -printf '%M %s %p %l\n' | sort -k3
} > "$OUT/layout.txt" 2>&1
cd "$BASE"
{
    date -Is
    hostname
    uname -srvmo
    qemu-system-arm --version
    "$PY" --version
    curl -V | head -1
    sha256sum sample.fw emu_boot_probe.py "$ARM/vmlinuz-6.1.0-50-armmp" "$ARM"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko
    cd "$ROOT"
    sha256sum bin/busybox app/bin/XGUI bin/xprop_srv etc/init.d/{rcS,sigmastar_init.sh} usr/script/fv_0_boot.sh customer/x_app_init.sh app/bin/xui_damon.sh webroot/{index.html,html/top.html,html/upgrade.html}
    grep -E '^(Model Info|Phone Model) *:' customer/userdata/default_sys_config.txt
} > "$OUT/environment.txt"
cd "$BASE"
# The supplied probe tears down its own guest before returning.
if [[ "$mode" == --all ]]; then
( cd "$HQ" && "$PY" "$BASE/emu_boot_probe.py" --rootfs "$ROOT" --probe "GET /" --json "$OUT/boot.json" ) > "$OUT/boot.log" 2>&1 && rc=0 || rc=$?
echo "$rc" > "$OUT/boot.rc"
if [ ! -f "$OUT/boot.json" ] && "$PY" -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then cp "$OUT/boot.log" "$OUT/boot.json"; fi
pgrep -a qemu-system | grep -F "$BASE/" > "$OUT/pgrep-after-probe.txt" || :
cat "$OUT/boot.log"
    [[ ! -s "$OUT/pgrep-after-probe.txt" ]]
fi
# Additional archives keep the firmware cpio and its console device intact.
mkdir -p "$ROOT/lab"
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do
    cp "$ARM/modules/$m.ko" "$ROOT/lab/"
done
cp "$OUT/lab-init.sh" "$ROOT/lab-init"
cp "$OUT/observe.sh" "$ROOT/lab/observe"
chmod 755 "$ROOT/lab-init" "$ROOT/lab/observe"
( cd "$ROOT"; find app customer lab lab-init -print0 | LC_ALL=C sort -z | cpio --null --quiet --owner=0:0 -o -H newc ) > "$W/extra.cpio"
cat "$W/base.cpio" "$W/extra.cpio" | gzip -1 > "$W/recovery.cpio.gz"
mkdir -p "$W/overlay/etc/init.d" "$W/overlay/lab"
touch "$W/overlay/lab/normal"
cp "$OUT/observe-normal.sh" "$W/overlay/lab/observe"
init=etc/init.d/sigmastar_init.sh
sed -e 's@^mount -t jffs2 mtd:userdata /userdata@echo "LAB: initialize RAM /userdata from /customer/userdata"\ncp -a /customer/userdata/. /userdata/@' \
    -e 's@mount -t squashfs /dev/mtdblock6 /customer@echo "LAB: /customer already packed into initramfs"@' \
    -e 's@mount -t squashfs /dev/mtdblock[57] /app@echo "LAB: /app already packed into initramfs"@' \
    "$ROOT/$init" > "$W/overlay/$init"
chmod 755 "$W/overlay/$init" "$W/overlay/lab/observe"
diff -u --label firmware/"$init" --label virt/"$init" "$ROOT/$init" "$W/overlay/$init" > "$OUT/normal-mounts.diff" || [ "$?" = 1 ]
( cd "$W/overlay"; printf '%s\n' "$init" lab/normal lab/observe | cpio --quiet --owner=0:0 -o -H newc ) > "$W/normal-overlay.cpio"
cat "$W/base.cpio" "$W/extra.cpio" "$W/normal-overlay.cpio" | gzip -1 > "$W/normal.cpio.gz"
mkdir -p "$W/props/usr/script" "$W/props/lab"
"$PY" - <<'PY'
from pathlib import Path
import os
src=Path(os.environ['ROOT'])/'usr/script'
files=sorted(src.glob('[0-9]*_productprop.txt'))
assert len(files)==10
sets=[f.read_bytes().splitlines() for f in files]
same=[row for row in sets[0] if b'=' in row and not row.startswith(b'#') and all(row in other for other in sets)]
assert b'sys.screen.resolution.ratio=132*64' in same
out=Path(os.environ['W'])/'props/usr/script/productprop.txt'
out.write_bytes(b'\r\n'.join(same)+b'\r\n')
print(out.read_text())
PY
cp "$W/props/usr/script/productprop.txt" "$OUT/shared-productprop.txt"
cp "$OUT/observe-common.sh" "$W/props/lab/observe"
chmod 755 "$W/props/lab/observe"
( cd "$W/props"; printf '%s\n' usr/script/productprop.txt lab/observe | cpio --quiet --owner=0:0 -o -H newc ) > "$W/props.cpio"
cat "$W/base.cpio" "$W/extra.cpio" "$W/normal-overlay.cpio" "$W/props.cpio" | gzip -1 > "$W/common.cpio.gz"
cp "$OUT/observe-extended.sh" "$W/props/lab/observe"
chmod 755 "$W/props/lab/observe"
( cd "$W/props"; printf '%s\n' usr/script/productprop.txt lab/observe | cpio --quiet --owner=0:0 -o -H newc ) > "$W/extended-overlay.cpio"
cat "$W/base.cpio" "$W/extra.cpio" "$W/normal-overlay.cpio" "$W/extended-overlay.cpio" | gzip -1 > "$W/extended.cpio.gz"

run_one() {
    if pgrep -a qemu-system | grep -F "$BASE/"; then return 1; fi
    "$PY" "$OUT/run_vm.py" "$1"
}
if [[ "$mode" == --all ]]; then
    run_one recovery
    run_one normal
    run_one common
fi
run_one extended
for name in console.log probes.txt netstat.txt host-ss.txt; do
    cp "$OUT/extended/$name" "$OUT/$name"
done
grep -aq 'LISTEN.*[/]XGUI' "$OUT/netstat.txt"
grep -aq '<title>Login</title>' "$OUT/extended/root6.http"
printf 'Confirmed XGUI and login page. Results: %s\n' "$OUT"
