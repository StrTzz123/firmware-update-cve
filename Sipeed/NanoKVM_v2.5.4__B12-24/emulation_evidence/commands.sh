#!/usr/bin/env bash
# Run on Tsinghua as the SSH user. This reproduces the run and refreshes the logs.
set -eu -o pipefail
# Only for this sample. Preserve previous out/ logs separately before replay.
umask 077
# Default replays all experiments. --web-only skips earlier QEMU attempts.
mode=${1:---all}
case "$mode" in --all|--web-only) ;; *) echo "usage: bash out/commands.sh [--all|--web-only]" >&2; exit 2;; esac
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B12-24"
base=$PWD; w=$PWD/_work; r=$w/rootfs; o=$base/out
export TMPDIR="$w/tmp" XDG_CACHE_HOME="$w/cache" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
mkdir -p "$o"
echo "ef0cb08086cb4e0cb03d73c69e7d53b94bbed74be061b55b13768f1916a0f057  sample.fw" | sha256sum -c -
mkdir "$w"
cleanup() {
    cd "$base"
    if pgrep -a qemu-system | grep -F "$w/" >"$o/qemu.after"; then
        echo "VM still referencing this workspace, preserving temporary files" >&2
        return 1
    fi
    sha256sum -c out/sample.sha256 >out/integrity.txt
    rm -rf -- "$base/_work"
    test ! -e "$base/_work" && echo "_work removed" >>out/integrity.txt
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
sha256sum sample.fw >out/sample.sha256
pgrep -a qemu-system | grep -F "$w/" >out/qemu.before || :
xz -dc sample.fw | dd bs=1M iflag=fullblock conv=sparse status=none of=_work/disk.img
dd if="$w/disk.img" of="$w/boot.fat" bs=1M skip=512B count=32 status=none
dd if="$w/disk.img" of="$w/root.img" bs=1M skip=33554944B count=1536 conv=sparse status=none
7z x -y -o"$w/boot" "$w/boot.fat" >out/boot-extract.log 2>&1
mkdir "$r"
debugfs -R "rdump / $r" "$w/root.img" >out/root-extract.log 2>&1
{
    date -Is; uname -sm; xz -l sample.fw; file sample.fw "$w/disk.img" "$w/boot.fat" "$w/root.img"
    7z l "$w/disk.img"; file "$w"/boot/*
    cat "$w"/boot/ver "$r"/etc/os-release "$r"/kvmapp/version
    for f in usr/sbin/init usr/bin/busybox kvmapp/kvm_system/kvm_system kvmapp/server/NanoKVM-Server kvmapp/server/dl_lib/libkvm.so; do
        echo "=== /$f ==="; file "$r/$f"; readelf -h "$r/$f"; readelf -A "$r/$f"
        readelf -d "$r/$f" | grep -E 'NEEDED|PATH' || :
    done
    echo '=== Full directory listing, relative to _work ==='
    (cd "$w"; find boot rootfs -printf '%y %m %s %p %l\n' | sort -k4)
} >out/layout.txt 2>&1
rm -f "$o/boot.json"
harness_rc=0
( cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$base/emu_boot_probe.py" --rootfs "$r" --probe "GET /" --json "$o/boot.json" ) >"$o/boot.log" 2>&1 || harness_rc=$?
echo "$harness_rc" >out/boot.rc
# Early returns print JSON only.
if [[ ! -s "$o/boot.json" ]] && python -m json.tool out/boot.log >/dev/null 2>&1; then cp out/boot.log out/boot.json; fi
# The vendor kernel is in a U-Boot FIT. Check that the offsets match this image.
python - <<'PY'
from pathlib import Path
import zlib,struct
s = Path('_work/boot/boot.sd').read_bytes()
assert s[:4] == bytes.fromhex("d00dfeed") and s[0xa4:].startswith(b'kernel-1')
size=struct.unpack_from('>I',s,0xd0)[0]
k=s[0xd8:0xd8+size]
assert k[48:53]==b'RISCV' and len(k)==size
Path('_work/Image.vendor').write_bytes(k)
Path('out/vendor.config').write_bytes(zlib.decompress(k.split(b'IKCFG_ST')[1],31))
PY
{ file _work/Image.vendor; sha256sum _work/Image.vendor; strings _work/Image.vendor | grep '^Linux version ' || :; qemu-system-riscv64 --version; } >out/kernel.txt
# Debian riscv64 generic kernel + static bootstrap only, extracted without installing packages.
mirror=https://mirrors.tuna.tsinghua.edu.cn/debian
# Package metadata from the run is in debian-packages.txt. Obtained with
# curl -qfsSL "$mirror/dists/trixie/main/binary-riscv64/Packages.xz" -o "$w/Packages.xz"
# Additional early GET / on the compat run only, recorded as early-compat.{http,log}:
# curl -q --noproxy '*' --http1.1 -ivsS --max-time 5 "http://127.0.0.1:$port/"
getdeb() {
    local name=$1 filename=$2 digest=$3
    curl -qfsSL --retry 2 --max-time 160 "$mirror/$filename" -o "$w/$name.deb"
    echo "$digest  _work/$name.deb" | sha256sum -c -
    dpkg-deb -x "$w/$name.deb" "$w/$name"
}
{
    getdeb bbstatic pool/main/b/busybox/busybox-static_1.37.0-6+b9_riscv64.deb 4add476d2b185c5b487c285b38d790f0881a7e4a8e2ddde835f917e770eb8633
    getdeb linux pool/main/l/linux/linux-image-6.12.117+deb13-riscv64_6.12.117-1_riscv64.deb f5d9424b6f6a4518197202effc7e8eeaa90f8d73466c2dba2470f6ea7fb4f55c
} >out/packages.log 2>&1
wait_for_slot() {
    # Other lab runs are independent. Never overlap our own guests or touch theirs.
    for i in $(seq 1 180); do
        if ! pgrep -a qemu-system | grep -F "$w/" >/dev/null; then
            if (( i > 10 )) || ! pgrep -a qemu-system >/dev/null; then return 0; fi
        fi
        sleep 2
    done
    echo "QEMU still in use" >&2; return 1
}
if [[ $mode == --all ]]; then
wait_for_slot
vend_rc=0
timeout -k 4s 22s qemu-system-riscv64 -M virt -cpu thead-c906 -smp 1 -m 512M -bios default \
    -display none -monitor none -serial stdio -no-reboot -nic none \
    -kernel "$w/Image.vendor" -drive file="$w/disk.img",format=raw,if=none,id=sd,snapshot=on -device virtio-blk-device,drive=sd \
    -append 'earlycon=uart8250,mmio,0x10000000 console=ttyS0,115200 keep_bootcon loglevel=8 root=/dev/vda2 rootfstype=ext4 rw rootwait panic=2' \
    </dev/null >out/console-vendor.log 2>&1 || vend_rc=$?
echo "$vend_rc" >out/vendor.rc
fi
mkdir -p "$w"/ram/{bin,newroot,dev,proc,sys}
cp "$w/bbstatic/usr/bin/busybox" "$w/ram/bin/"
python out/modules.py >out/modules.log
pack_initrd() {
    install -m755 "$o/$1" "$w/ram/init"
    install -m755 "$o/$2" "$w/ram/report"
    (cd "$w/ram"; find . -print0 | cpio --null -o -H newc --owner=0:0 2>"$o/cpio.log" | gzip -1 >"$w/ram.gz")
}
if [[ $mode == --all ]]; then pack_initrd init report; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
if [[ $mode == --all ]]; then python out/run_vm.py -virt thead-c906 100; fi
python - <<'PY'
from pathlib import Path
s=Path('out/init').read_text()
i=s.index("echo '[B12] Testing")
Path('out/init-compat').write_text(s[:i]+"""echo '[B12] Bind firmware non-vector T-Head musl over v0p7 loader'
mount -o bind /newroot/usr/lib/ld-musl-riscv64xthead.so.1 /newroot/usr/lib/ld-musl-riscv64v0p7_xthead.so.1 || exit 1
"""+s[i:])
PY
if [[ $mode == --all ]]; then pack_initrd init-compat report; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
if [[ $mode == --all ]]; then python out/run_vm.py -compat thead-c906 120; fi
{
    cd "$r"
    for f in usr/lib/ld-musl-riscv64{,xthead,v0p7_xthead}.so.1; do
        file "$f"; readelf -A "$f"; sha256sum "$f"
    done
    llvm-objdump -d --mattr=+v --start-address=0x1c73c --stop-address=0x1c758 usr/lib/ld-musl-riscv64v0p7_xthead.so.1
    sha256sum kvmapp/server/{web/index.html,NanoKVM-Server} kvmapp/kvm_system/kvm_system usr/sbin/init usr/bin/busybox
    cd "$base"
} >out/runtime.txt 2>&1
{
    echo "FAT and ext4 extraction"
    grep -E 'Everything is Ok|^Files:|^Size:' out/boot-extract.log
    awk 'NR>1 && /while changing ownership/ {a++;next} NR>1{b++} END{print "debugfs chown warnings:",a+0,"other messages after banner:",b+0}' out/root-extract.log
    awk '$4=="rootfs" || $4 ~ /^rootfs\// {n++; cnt[$1]++} END{print "rootfs entries:",n; for(k in cnt)print k,cnt[k]}' out/layout.txt
    debugfs -R 'stat /kvmapp/server/NanoKVM-Server' "$w/root.img"
    debugfs -R 'stat /usr/sbin/init' "$w/root.img"
    echo "Vendor module vermagic"
    strings "$r/mnt/system/ko/soph_base.ko" | grep '^vermagic=' || :
    echo "Generic kernel"
    file "$w"/linux/boot/vmlinux-*
    sha256sum "$w"/linux/boot/vmlinux-*
    grep -E '^CONFIG_(VIRTIO_(NET|BLK|MMIO)|EXT4_FS|SERIAL_OF_PLATFORM)=' "$w"/linux/boot/config-*
    echo "Startup order"
    cat "$r"/etc/inittab
    ls -1 "$r"/etc/init.d
    grep -nE 'migrate|kvm_system/kvm_system|NanoKVM-Server|^    start_services' "$r"/etc/init.d/S95nanokvm
} >out/details.txt 2>&1
if [[ $mode == --all ]]; then wait_for_slot; fi
install -m755 "$o/observe" "$w/ram/observe"
if [[ $mode == --all ]]; then pack_initrd init-scalar report-scalar; fi
if [[ $mode == --all ]]; then python out/run_vm.py -scalar thead-c906 120; fi
# The recorded scalar trial was stopped early after three S01fs samples and a 4s GET timeout.
# A replay may run to the full deadline.
if [[ $mode == --all ]]; then pack_initrd init-ash report-ash; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
if [[ $mode == --all ]]; then python out/run_vm.py -ash thead-c906 130; fi
python - <<'PY'
from pathlib import Path
s=Path('out/init-ash').read_text().replace("echo '[B12] Testing original userspace'", """echo '[B12] Use same generic loader for non-vector T-Head binaries'
mount -o bind /newroot/usr/lib/ld-musl-riscv64.so.1 /newroot/usr/lib/ld-musl-riscv64xthead.so.1 || exit 1
ip link set eth0 up
ip link show eth0
echo '[B12] Testing original userspace'""")
Path('out/init-net').write_text(s)
s=Path('out/report-ash').read_text().replace('    $b timeout 5 netstat -lntup\n    $b netstat -lntup','    $b timeout 5 /usr/bin/netstat -lntu').replace('    $b sync','''    $b sync
    if [ "$delay" = 8 ] && ! $b pidof NanoKVM-Server >/dev/null && [ -x /tmp/server/NanoKVM-Server ]; then
        echo '[B12] diagnostic restart after missing server, trace file opens only'
        $b timeout 8 /usr/bin/strace -o /tmp/boot-io -e trace=openat,access /tmp/server/NanoKVM-Server
        echo "[B12] restart rc=$?"
        $b tail -30 /tmp/boot-io
    fi''')
Path('out/report-net').write_text(s)
PY
if [[ $mode == --all ]]; then pack_initrd init-net report-net; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
if [[ $mode == --all ]]; then python out/run_vm.py -net thead-c906 105; fi
{
    clang --version
    ld.lld --version
    clang --target=riscv64-linux-musl -march=rv64gc -mabi=lp64d -O2 -fPIC -ffreestanding -c out/video_unavailable.c -o "$w/video.o"
    ld.lld -m elf64lriscv -shared -soname libkvm.so -o "$w/ram/libkvm.so" "$w/video.o"
    file "$w/ram/libkvm.so"; sha256sum "$w/ram/libkvm.so"
    echo 'Video symbols imported from the original libkvm.so'
    comm -12 <(nm -D -u "$r/kvmapp/server/NanoKVM-Server" | awk '{print $NF}' | sort) <(nm -D --defined-only "$r/kvmapp/server/dl_lib/libkvm.so" | awk '{print $NF}' | sort)
    echo 'No-video trial library'
    nm -D "$w/ram/libkvm.so"
} >out/video-build.log 2>&1
install -m755 "$o/S94b12net" "$w/ram/S94b12net"
python - <<'PY'
from pathlib import Path
s=Path('out/init-net').read_text()
s=s.replace("cp /report /newroot/b12/report", """cp /report /newroot/b12/report
cp /S94b12net /newroot/etc/init.d/S94b12net
mkdir /newroot/b12/video
cp /libkvm.so /newroot/b12/video/""")
Path('out/init-web').write_text(s)
PY
if [[ $mode == --all ]]; then pack_initrd init-web report-web; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
if [[ $mode == --all ]]; then python out/run_vm.py -web thead-c906 115; fi
if [[ $mode == --all ]]; then wait_for_slot; fi
# Keep the firmware's libgcc runtime dependency for frame registration.
{
    llvm-addr2line -f -e "$r/kvmapp/server/NanoKVM-Server" 0x11ce2
    nm -D "$r/usr/lib/libgcc_s.so.1" | grep 'register_frame_info'
    ld.lld -m elf64lriscv -shared -soname libkvm.so -o "$w/ram/libkvm.so" "$w/video.o" --no-as-needed "$r/usr/lib/libgcc_s.so.1"
    sha256sum "$w/ram/libkvm.so"
    readelf -d "$w/ram/libkvm.so" | grep -E 'NEEDED|SONAME'
} >out/video-runtime.log 2>&1
if [[ $mode == --all ]]; then pack_initrd init-web report-web; fi
if [[ $mode == --all ]]; then python out/run_vm.py -runtime thead-c906 135; fi
if [[ $mode == --all ]]; then python out/check_http.py -runtime >out/http-runtime.json; fi
# Isolated USB gadget model and no-video library in a fresh guest, with a stock service launch.
sed 's/inet_diag tcp_diag udp_diag unix_diag/inet_diag tcp_diag udp_diag unix_diag libcomposite usb_f_hid usb_f_acm usb_f_rndis usb_f_mass_storage dummy_hcd/' out/modules.py >"$w/modules-auto.py"
python "$w/modules-auto.py" >out/modules-auto.log
python - <<'PY'
from pathlib import Path
s=Path('out/init-web').read_text().replace('cp /libkvm.so /newroot/b12/video/',"""cp /libkvm.so /newroot/b12/video/
echo '[B12] Mount no-video library only inside this guest for S95nanokvm'
mount -o bind /newroot/b12/video/libkvm.so /newroot/kvmapp/server/dl_lib/libkvm.so || exit 1""")
Path('out/init-auto').write_text(s)
s=Path('out/report-web').read_text().split('snapshot stock')[0]
s+="""
echo '[B12] Verify S95nanokvm application and video library'
$b sha256sum /tmp/server/NanoKVM-Server /tmp/server/dl_lib/libkvm.so /b12/video/libkvm.so
$b cat /sys/kernel/config/usb_gadget/g0/bcdDevice
$b ls /sys/class/udc
snapshot automatic-no-video
$b sleep 20
snapshot automatic-no-video
echo '[B12] DONE'
"""
Path('out/report-auto').write_text(s)
PY
pack_initrd init-auto report-auto
wait_for_slot
python out/run_vm.py -auto thead-c906 130
python out/check_http.py -auto >out/http-auto.json
for stem in console.log netstat.txt probes.txt state.txt host-ss.txt; do
    cp "out/${stem%.*}-auto.${stem##*.}" "out/$stem"
done
python - <<'PY'
from pathlib import Path
import json,re,hashlib
o=Path('out')
v=json.loads((o/'vm-auto.json').read_text())
d=json.loads((o/'http-auto.json').read_text())
c=(o/'console.log').read_bytes()
expected=hashlib.sha256(Path('_work/rootfs/kvmapp/server/NanoKVM-Server').read_bytes()).hexdigest()
a={
 'original_server_sha256':expected,
 'original_binary_in_tmp':(expected+'  /tmp/server/NanoKVM-Server').encode() in c,
 'runlevel_3':b'Entering runlevel: 3' in c,
 'login_prompt':b'login:' in c,
 'usb_emulated':b'Product: NanoKVM' in c,
 'video_library':'video_unavailable.c, linked with the firmware libgcc_s.so.1',
 'guest_eth0':'10.0.2.15/24' if b'inet 10.0.2.15/24' in c else None,
 'guest_usb0':'10.1.0.1/24' if b'inet 10.1.0.1/24' in c else None,
 'loopback_port_during_run':v['host_port'],
 'two_confirmed_listeners':len(re.findall(rb'tcp\s+LISTEN.*?:80\s+.*?NanoKVM-Server',c))==2,
 'two_matching_responses':len(v['probes'])==2 and len(d['requests'])==2 and all(x.get('status')==200 and x.get('same_as_index') for x in d['requests']),
 'kvm_system_signal_11':bool(re.search(rb'kvm_system\[\d+\]: unhandled signal 11',c)),
 'stop':v.get('stop')
}
(o/'result.json').write_text(json.dumps(a,indent=2)+'\n')
print(json.dumps(a,indent=2))
PY
