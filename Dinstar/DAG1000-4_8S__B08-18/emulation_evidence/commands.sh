#!/usr/bin/env bash
# Run on Tsinghua using: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-18/out/commands.sh'
# Replay in a new folder under out/. Keep the initial evidence unchanged.
# By default run only the final guest. ALL_ROUNDS=1 runs every attempt in sequence.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-18"
export RUN=$PWD
test -f sample.fw
test -f emu_boot_probe.py
if ! mkdir _work; then echo '_work already exists, leaving it untouched' >&2; exit 1; fi
export TMPDIR=$PWD/_work/tmp XDG_CACHE_HOME=$PWD/_work/cache PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
DEST=$(mktemp -d "$PWD/out/replay.XXXXXXXX")
export DEST
BASE=$DEST
finish() {
    cd "$RUN"
    DEST=$BASE
    pgrep -a qemu-system | grep -F "$RUN/_work/" > "$DEST/pgrep-own.txt" || :
    if [[ -s "$DEST/pgrep-own.txt" ]]; then
        echo "QEMU still in use, preserving workspace" >&2
        exit 1
    fi
    rm -rf -- "$RUN/_work"
    sha256sum -c out/sample.sha256
    echo "$DEST"
}
trap finish EXIT
sha256sum -c out/sample.sha256
sha256sum sample.fw > "$DEST/sample.sha256"
# Inspection of supplied helper and archive, no execution of guest binaries on the host.
cat emu_boot_probe.py >/dev/null
mkdir -p _work/package
tar -xzf sample.fw -C _work/package --no-same-owner --no-same-permissions package dagpkgark.ldf
{
    date -Is
    cat "$DEST/sample.sha256"
    file sample.fw
    tar -tvzf sample.fw
    file _work/package/*
    od -Ax -tx1z -N128 _work/package/dagpkgark.ldf
} > "$DEST/layout.txt"

( cd _work && HOME=$PWD binwalk package/dagpkgark.ldf ) >> "$DEST/layout.txt"
tail -c +49 _work/package/dagpkgark.ldf > _work/payload.gz
gzip -dc _work/payload.gz > _work/payload
mkdir -p _work/rootfs
python - <<'PY' >>"$DEST/layout.txt"
import tarfile, pathlib
with tarfile.open('_work/payload','r:') as f:
    assert all(m.isfile() and m.name not in ('.','..') and '/' not in m.name for m in f)
    print("Payload regular files:",len(f.getmembers()))
PY
tar -xf _work/payload --no-same-owner --no-same-permissions -C _work/rootfs
(
    file _work/payload*
    tar -tvf _work/payload
    cd _work/rootfs
    file -- *
    for f in firmware web startapp monapp board_sync proxy-plugin; do
        echo "### $f"
        if readelf -h "$f"; then
            readelf -l "$f" | grep interpreter || true
            readelf -d "$f" | grep NEEDED || true
            readelf -A "$f" || true
        fi
    done
) >>"$DEST/layout.txt" 2>&1

(
    cd _work/rootfs
    HOME=$PWD/.. binwalk firmware web
    for pair in firmware:app web:web.tar; do
        tail -c +49 "${pair%:*}" | gzip -dc > "../${pair#*:}"
    done
    cd ..
    file app web.tar
    readelf -h app
    readelf -l app | grep interpreter
    readelf -d app | grep NEEDED
    readelf -A app
    tar -tvf web.tar
) >>"$DEST/layout.txt" 2>&1

r="$RUN/_work/rootfs"
mkdir -p "$r"/{tmp/web,bin,sbin,lib,flash/apps,flash/modules,flash/scripts,backup/apps,userfs,usr/sbin,etc/config}
mkdir "$r"/flash/apps/package
mv "$r"/*.* "$r"/flash/apps/package/ 
# Move extensionless filenames too, leaving only the staged directories in /.
find "$r" -maxdepth 1 -type f -exec mv -t "$r/flash/apps/package/" {} +
p="$r/flash/apps/package"
cp "$p"/{libcodecarm.so,libjson-c.so.2,libnats.so,libpcmapi.rk3308.ag.so} "$r"/lib/
ln -s libnats.so "$r"/lib/libnats.so.3.9
cp "$p"/{board_sync,boardlog,devinfo_iad} "$r"/bin/
cp "$p"/*.ko "$r"/flash/modules/
cp "$p"/{*.sh,*.script} "$r"/flash/scripts/
cp "$p"/rc.start "$r"/flash/rc.start
cp "$p"/startapp "$r"/flash/apps/startapp.sh
cp "$p"/{board_sync,monapp,gnatsd.conf,libnats.so,libjson-c.so.2} "$r"/backup/apps/
cp "$p"/{log.json,cdrsrv.json} "$r"/userfs/
cp "$p"/config_default "$r"/userfs/config
cp "$p"/config_default "$r"/userfs/config_bak
install -m 755 _work/app "$r/tmp/app"
python - <<'PY' >>"$DEST/layout.txt"
from pathlib import PurePosixPath
import tarfile
with tarfile.open('_work/web.tar','r:') as t:
    assert all((x.isfile() or x.isdir()) and not x.name.startswith("/") and ".." not in PurePosixPath(x.name).parts for x in t)
    print('Web files:',sum(x.isfile() for x in t))
    t.extractall('_work/rootfs/tmp/web')
PY
{
    echo '### Modules'
    grep -a -o 'vermagic=[^[:cntrl:]]*' "$r"/flash/modules/*.ko
    echo '### Staged application tree before adding any external system files'
    (cd "$r"; find . -printf '%y %s %p %l\n' | LC_ALL=C sort -k3)
} >>"$DEST/layout.txt"

{
    echo '### Original XML manifest and selected startup facts (server paths relative to run)'
    sed -n '3,4p' _work/package/package
    cmp _work/package/package "$p/package" && echo 'outer/inner package manifests match'
    grep -n 'name="web_port"' "$p/config_default"
    grep -n -E '^(res_flag=|.*board="32s-24s"|.*boardid -eq "6")' "$p/network.sh"
    readelf -p .comment "$p/configdev.ko"
    sha256sum _work/app "$r/tmp/app" "$p/rc.start" "$r/flash/rc.start" "$p/startapp" "$r/flash/apps/startapp.sh"
    file "$p/upgrade"
    gzip -dc "$p/upgrade" | grep -nE 'rc\.start|/flash/apps/startapp.sh|imageupgrade.sh|/flash/apps/startdsp.sh'
    echo '### Original path references'
    grep -nE 'RUN_PROC_DIR=|UNZIPAPP=|start web ret|start app ret|\$RUN_PROC_DIR/app &|^start_app$' "$p/startapp"
} >> "$DEST/layout.txt" 2>&1

rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-18/emu_boot_probe.py --rootfs "$r" --probe "GET /" --json "$DEST/boot.json" > "$DEST/boot.log" 2>&1 ) || rc=$?
echo "$rc" > "$DEST/boot.exit"
if [[ ! -e "$DEST/boot.json" ]]; then
    # The supplied script prints JSON but skips --json on early return.
    if python -m json.tool "$DEST/boot.log" >/dev/null; then cp "$DEST/boot.log" "$DEST/boot.json"; fi
fi

# Runtime packages are unpacked under _work only, never installed on the host.
mkdir -p _work/debs _work/debroot
(
 cd _work/debs
 for path in b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb g/glibc/libc6_2.31-13+deb11u11_armhf.deb o/openssl/libssl1.1_1.1.1w-0+deb11u1_armhf.deb g/gcc-10/libgcc-s1_10.2.1-6_armhf.deb; do
    name=${path##*/}
    curl -q -fsSL --max-time 90 --retry 2 "https://deb.debian.org/debian/pool/main/$path" -o "$name"
    grep -F "  $name" "$RUN/out/debs.sha256" | sha256sum -c -
    dpkg-deb -f "$name" Package Architecture Version
    sha256sum "$name"
    dpkg-deb -x "$name" ../debroot
 done
) >"$DEST/runtime.txt" 2>&1
r="$RUN/_work/rootfs"
p="$r/flash/apps/package"
k="$HOME/datasets/kernels/arm_virt"
mkdir -p "$r"/{dev,proc,sys,run,root,lab/compat,usr/bin,usr/lib,dev/pts,dev/shm,var/log,var/run,var/tmp,log,data,flash/etc,etc/ppp,etc/init.d,backup/scripts}
cp _work/debroot/bin/busybox "$r/bin/"
ln -s busybox "$r/bin/sh"
cp -a _work/debroot/lib/arm-linux-gnueabihf/*.so* "$r/lib/"
cp -a _work/debroot/usr/lib/arm-linux-gnueabihf/lib{crypto,ssl}.so.1.1 "$r/lib/"
cp "$k"/modules/{virtio_mmio,virtio-rng,virtio_net,failover,net_failover}.ko "$r/lab/"
cp "$p"/{ip-up,ip-down,ipv6-up,ipv6-down,options.pppoe.ipv4,options.pppoe.ipv6} "$r/flash/scripts/"
cp "$p"/{libcodecarm.so,libpcmapi.rk3308.ag.so,devinfo_iad} "$r/flash/apps/"
printf '127.0.0.1 localhost\n' > "$r/etc/hosts"
printf 'root:x:0:0:root:/root:/bin/sh\n' > "$r/etc/passwd"
printf 'root:x:0:\n' > "$r/etc/group"
touch "$r/etc/sysctl.conf"
( cd _work
  readelf -Ws app | awk '$7=="UND" && NF>=8 && $8 !~ /@/ && $5!="WEAK" {print $8}' | LC_ALL=C sort -u > imports
  readelf -Ws rootfs/lib/libcodecarm.so | awk '$7!="UND" && NF>=8 {print $8}' | LC_ALL=C sort -u > exports
  LC_ALL=C comm -23 imports exports > unaccounted
  echo 'Global unversioned imports in app and how many are absent from libcodecarm.so'
  wc -l imports unaccounted
  test ! -s unaccounted
  echo 'No functions implemented in these three supplemental DSOs.'
  for name in libubox.so libuci.so libspiarm.so; do
      clang --target=arm-linux-gnueabihf -march=armv7-a -mfloat-abi=hard -mfpu=vfpv3-d16 -nostdlib -fuse-ld=lld -x c /dev/null -shared -Wl,-soname,"$name" -o "$r/lab/compat/$name"
      file "$r/lab/compat/$name"
      readelf -W --dyn-syms "$r/lab/compat/$name"
  done
  qemu-system-arm --version
  sha256sum "$k"/vmlinuz-6.1.0-50-armmp "$r"/lab/*.ko app
) >>"$DEST/runtime.txt" 2>&1
# Replacement only for the two enclosed gzip members used at boot.
cat >"$r/flash/apps/unzipapp" <<'GUEST_UNPACK'
#!/bin/sh
case "$1:$2" in
 /flash/apps/package/firmware:/tmp/app.gz|/flash/apps/package/web:/tmp/web.gz)
    /bin/busybox tail -c +49 "$1" > "$2" && /bin/busybox gzip -t "$2" ;;
 *) exit 1 ;;
esac
GUEST_UNPACK
chmod 755 "$r/flash/apps/unzipapp"

# Original guest and controller scripts are archived with each run.
run_guest() {
    local src="$1"
    mkdir -p "$DEST"
    cp "$src/guest-init.sh" out/run_vm.py "$DEST/"
    r="$RUN/_work/rootfs"
    install -m755 "$DEST/guest-init.sh" "$r"/lab/init
    ( cd "$r"; find . -print0 | LC_ALL=C sort -z | cpio -o --quiet -0 --owner=0:0 -H newc ) | gzip -1 > _work/boot.cpio.gz
    python "$DEST/run_vm.py"
}

if [[ ${ALL_ROUNDS:-0} == 1 ]]; then
    DEST="$BASE/01-baseline"
    run_guest "out/01-baseline"
    DEST=$BASE
fi
(
cd _work/debs
path=l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
name=${path##*/}
curl -q -fSsL --max-time 150 --retry 2 "https://deb.debian.org/debian/pool/main/$path" -o "$name"
grep -F "  $name" "$RUN/out/debs.sha256" | sha256sum -c -
    dpkg-deb -f "$name" Package Architecture Version
sha256sum "$name"
dpkg-deb --fsys-tarfile "$name" | tar -x -C ../debroot -f - ./lib/modules/6.1.0-50-armmp/kernel/drivers/watchdog/softdog.ko ./boot/vmlinuz-6.1.0-50-armmp
cmp ../debroot/boot/vmlinuz-6.1.0-50-armmp "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
cp ../debroot/lib/modules/6.1.0-50-armmp/kernel/drivers/watchdog/softdog.ko ../rootfs/lab/
sha256sum ../rootfs/lab/softdog.ko
) >> "$DEST/runtime.txt" 2>&1
(
cd _work/debs
path=s/strace/strace_5.10-1_armhf.deb
name=${path##*/}
curl -q -fsSL --max-time 60 --retry 2 "https://deb.debian.org/debian/pool/main/$path" -o "$name"
grep -F "  $name" "$RUN/out/debs.sha256" | sha256sum -c -
    dpkg-deb -f "$name" Package Architecture Version
sha256sum "$name"
dpkg-deb -x "$name" ../debroot
cp ../debroot/usr/bin/strace ../rootfs/lab/
readelf -d ../rootfs/lab/strace | grep NEEDED
) >>"$DEST/trace-runtime.txt" 2>&1

if [[ ${ALL_ROUNDS:-0} == 1 ]]; then
    DEST="$BASE/02-softdog"
    run_guest "out/02-softdog"
    DEST=$BASE
fi

if [[ ${ALL_ROUNDS:-0} == 1 ]]; then
    DEST="$BASE/03-version"
    run_guest "out/03-version"
    DEST=$BASE
fi

if [[ ${ALL_ROUNDS:-0} == 1 ]]; then
    DEST="$BASE/04-board"
    run_guest "out/04-board"
    DEST=$BASE
fi

if [[ ${ALL_ROUNDS:-0} == 1 ]]; then
    DEST="$BASE/05-listeners"
    run_guest "out/05-listeners"
    DEST=$BASE
fi

run_guest out
