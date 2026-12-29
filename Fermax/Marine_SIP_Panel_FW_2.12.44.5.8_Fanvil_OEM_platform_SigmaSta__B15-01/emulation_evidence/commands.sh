#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B15-01/out/commands.sh
# Replays the run, replacing generated logs.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-01"
export BASE="$PWD" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/tmp" XDG_CONFIG_HOME="$PWD/_work/tmp"
umask 077
mkdir -p out
mkdir _work
function finish_run {
    cd "$BASE" || return 1
    # Record only B15-01 processes on the shared server.
    if pgrep -a qemu-system | grep -F "$BASE/" >out/qemu_final.txt; then
        echo 'Unexpected live B15-01 VM. Retaining its working files.' >&2
        return 1
    fi
    rm -rf -- "$BASE/_work"
    {
        date -Is
        echo 'pgrep -a qemu-system, filtered by B15-01 path: no matching process'
        test ! -e "$BASE/_work" && echo '_work removed'
        sha256sum -c out/sample.sha256
    } >out/cleanup.txt
}
trap finish_run EXIT
mkdir "$TMPDIR"
sha256sum -c out/sample.sha256
7z x -o_work/zip sample.fw >out/unpack.log
z=(_work/zip/*/*.z)
{ 7z l sample.fw; file "$z"; sha256sum "$z"; binwalk "$z"; } >out/layout.txt 2>&1
for pair in rootfs:2255056 part2:9504976 part3:14043344; do
    d="_work/${pair%:*}"
    off="${pair#*:}"
    echo "=== $d offset $off ===" >>out/layout.txt
    unsquashfs -o "$off" -s "$z" >>out/layout.txt
    unsquashfs -o "$off" -ll "$z" >>out/layout.txt
    rc=0
    unsquashfs -processors 4 -no-progress -o "$off" -d "$d" "$z" >>out/unpack.log 2>&1 || rc=$?
    echo "unsquashfs $d exit=$rc" >>out/unpack.log
    test "$rc" -eq 0 && test -d "$d" || exit 1
done
{
    printf '\n=== Extracted file tree, guest mounts: part2 -> /customer, part3 -> /config ===\n'
    find _work/rootfs _work/part2 _work/part3 -printf '%y %m %s %p %l\n' | LC_ALL=C sort
    tar tzvf _work/part2/share/etc.tar.gz
    for f in _work/part2/bin/I10V _work/rootfs/bin/busybox _work/rootfs/sbin/{post,getFirstEvent} _work/part3/config_tool; do
        file "$f"; readelf -h "$f"; readelf -A "$f"
    done
    readelf -d _work/part2/bin/I10V
    ls -l _work/rootfs/usr/sbin/httpd
    for f in _work/rootfs/etc/{inittab,fstab,init.d/rcS,init.d/sigmastar_init.sh} _work/part2/demo.sh _work/rootfs/bin/daemon.sh; do
        echo "=== $f ==="; cat "$f"
    done
} >>out/layout.txt 2>&1
export GOCACHE="$TMPDIR/gocache" GOPATH="$TMPDIR/gopath" GOTELEMETRY=off GOFLAGS='-buildvcs=false' GOTMPDIR="$TMPDIR"
pgrep -a qemu-system | grep -F "$BASE/" >out/qemu_before.txt && exit 2
rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-01/emu_boot_probe.py --rootfs "$BASE/_work/rootfs" --probe "GET /" --json ~/lab_runs/B15-01/out/boot.json > ~/lab_runs/B15-01/out/boot.log 2>&1 ) || rc=$?
echo "$rc" >out/boot.exit
pgrep -a qemu-system | grep -F "$BASE/" >out/qemu_after_probe.txt && exit 2

( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python "$BASE/out/observe.py" --rootfs "$BASE/_work/rootfs" --probe 'GET /' --json "$BASE/out/observed.json" >"$BASE/out/observed.log" 2>&1 )
pgrep -a qemu-system | grep -F "$BASE/" >out/qemu_after_observer.txt && exit 2
true
function run_firmware_guest {
    local mode="$1"
    mkdir -p "out/$mode"
    if pgrep -a qemu-system | grep -F "$BASE/"; then return 2; fi
    python out/build_ramfs.py "$mode" >"out/$mode/build.log" 2>&1
    python out/guest.py "$mode" >"out/$mode/run.log" 2>&1
    if pgrep -a qemu-system | grep -F "$BASE/"; then return 2; fi
}
run_firmware_guest stock
python out/adapt.py
clang --target=armv7-linux-gnueabihf -fuse-ld=lld -fPIC -shared -nostdlib -ffreestanding -Wl,--hash-style=sysv -o _work/audio.so out/audio.c
run_firmware_guest normal
run_firmware_guest maintenance
clang --target=armv7-linux-gnueabihf -fuse-ld=lld -fPIC -shared -nostdlib -ffreestanding -Wl,--hash-style=sysv -o _work/noaudio.so out/noaudio.c
GOOS=linux GOARCH=arm GOARM=7 CGO_ENABLED=0 GOPROXY=off go build -trimpath -ldflags='-s -w' -o _work/rename_nic out/rename_nic.go
run_firmware_guest noaudio
run_firmware_guest managed
{
  date -Is
  uname -srm
  qemu-system-arm --version
  python --version
  go version
  clang --version
  curl --version
  file "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
  sha256sum emu_boot_probe.py "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp" "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,virtio_net,virtio-rng,failover,net_failover}.ko
  sha256sum _work/*.cpio _work/part2/bin/I10V _work/rootfs/bin/busybox
  grep -E '^CONFIG_(BRIDGE|DEVTMPFS|VIRTIO|VIRTIO_NET|UBIFS_FS|SQUASHFS|MTD|AEABI|VFP|NEON)=' "$HOME/datasets/kernels/arm_virt/config-6.1.0-50-armmp"
} >out/environment.txt 2>&1
{
  printf '\n=== Product and CGI executables ===\n'
  cat _work/rootfs/etc/product _work/part2/share/etc/version.txt
  echo
  for f in _work/rootfs/webroot/cgi-bin/*; do file "$f"; readelf -h "$f"; done
} >>out/layout.txt 2>&1
python out/check.py >out/verification.txt
