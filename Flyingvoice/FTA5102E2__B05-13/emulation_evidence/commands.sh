#!/usr/bin/env bash
# SSH entry: ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-13 && bash out/commands.sh'
# Replay the stages in order. Write new logs to out/replay-*/ and retain the original record.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B05-13
BASE=$PWD
test -f sample.fw && test -f emu_boot_probe.py
sha256sum -c out/sample.sha256
# A fresh subdirectory keeps replay evidence separate from this run.
mkdir "$BASE/_work"
DEST="$BASE/out/replay-$(date +%Y%m%dT%H%M%S)-$$"
cd "$BASE/_work"
mkdir out
cp "$BASE"/out/{*.sh,*.py,nvram.c,nic.S} out/
ln -s "$BASE/sample.fw" sample.fw
ln -s "$BASE/emu_boot_probe.py" emu_boot_probe.py
set -eu
export RUN=$PWD PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$RUN/_work/tmp" XDG_CACHE_HOME="$RUN/_work/cache" XDG_CONFIG_HOME="$RUN/_work/config" XDG_DATA_HOME="$RUN/_work/data"
export PY="$HOME/.conda/envs/iotverify/bin/python"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
box=(bwrap --unshare-net --die-with-parent --ro-bind / / --bind "$RUN" "$RUN" --bind "$TMPDIR" /tmp --dev /dev --)
check_idle() {
    if pgrep -a qemu-system | grep -E 'B05-13-|/B05-13/_work/' >/dev/null; then
        echo "B05-13 QEMU still present" >&2
        return 1
    fi
}
finish() {
    cd "$BASE"
    if check_idle; then
        mv -T -- "$RUN/out" "$DEST" || return 1
        rm -rf -- "$BASE/_work"
        sha256sum -c out/sample.sha256
        printf 'Replay evidence in %s\n' "$DEST"
    fi
}
trap finish EXIT
check_idle
"${box[@]}" "$PY" "$BASE/emu_boot_probe.py" --help >out/help.txt
sha256sum sample.fw >out/sample.sha256
HOME="$RUN/_work" binwalk sample.fw >out/binwalk.txt 2>&1
unsquashfs -no-progress -p 2 -no-xattrs -o 1441888 -d _work/rootfs sample.fw >out/extract.log 2>&1
(
{
    cat out/sample.sha256 out/binwalk.txt
    unsquashfs -s -o 1441888 sample.fw
    cd _work/rootfs
    ls -l init sbin/init sbin/httpd bin/sh
    for f in bin/busybox sbin/goahead bin/ralink_init usr/sbin/ipphone; do
        file "$f"
        readelf -h "$f"
        readelf -l "$f" | grep -i interpreter || :
        readelf -d "$f" | grep NEEDED || :
    done
    printf '\nSquashFS extracted tree (mode, bytes, path, symlink target)\n'
    find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} >out/layout.txt
)
{
    date -Ins
    file sample.fw
    "$PY" - <<'FWK'
from pathlib import Path
import lzma,re,struct
img=Path('sample.fw').read_bytes()
u=96
print('Board tag:',img[56:80].split(b'\0')[0])
n=struct.unpack_from('>I',img,u+12)[0]
v=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE,memlimit=96*1024*1024).decompress(img[u+64:u+64+n],max_length=8*1024*1024)
print('Kernel text found in sample:',re.findall(br'Linux version [^\0\n]{1,200}',v)[:1])
FWK
    strings _work/rootfs/lib/modules/nvram_test.ko | grep '^vermagic='
    grep -E '^(vendor|product_id|sw_version|hw_device|hw_version|buildtime)=' _work/rootfs/etc_ro/dev.conf
    cat _work/rootfs/etc_ro/inittab
    grep -anE '^(insmod nvram|mknod /dev/fv_nvram|device_init.sh|internet.sh|goahead.sh|echo start finish)' _work/rootfs/etc_ro/rcS
    qemu-system-mipsel --version
    clang --version | head -1
    "$PY" --version
    sha256sum emu_boot_probe.py "$HOME"/datasets/kernels/{vmlinux-4.19.0-21-4kc-malta,malta_419_modules/*.ko} "$HOME"/datasets/ac1206/squashfs-root/bin/busybox
} >out/environment.txt
# The original --json and stdout paths were ~/lab_runs/B05-13/out/{boot.json,boot.log}.
# The per-run output path is substituted on replay. The serial wrapper only adds logging.
cat >_work/serial-qemu <<'B0513_QEMU'
#!/bin/bash
args=()
while (($#)); do
  if [[ "$1" == -serial && "$2" == unix:* ]]; then
    sock=${2#unix:}
    args+=(-chardev "socket,id=b05,path=${sock%%,*},server=on,wait=off,logfile=$RUN/out/probe-console.log" -serial chardev:b05)
    shift 2
  else
    args+=("$1")
    shift
  fi
done
printf '%q ' /usr/bin/qemu-system-mipsel "${args[@]}" >"$RUN/out/probe-qemu.txt"
exec /usr/bin/qemu-system-mipsel "${args[@]}"
B0513_QEMU
chmod +x _work/serial-qemu
export IOT_QEMU_MIPSEL="$RUN/_work/serial-qemu"
pgrep -a qemu-system | cut -d' ' -f1-2 >out/qemu-before.txt || true
rc=0
(
 cd ~/IotAgentQemu
 "${box[@]}" ~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-13/emu_boot_probe.py --rootfs "$RUN/_work/rootfs" --probe "GET /" --json "$RUN/out/boot.json" > "$RUN/out/boot.log" 2>&1
) || rc=$?
echo "$rc" >out/boot.rc
unset IOT_QEMU_MIPSEL
check_idle
for stage in native compat diag; do
    bash out/pack.sh "$stage"
    "${box[@]}" "$PY" out/run-vm.py "$stage" >"out/$stage-run.log" 2>&1
    check_idle
done
"$PY" out/report.py
pgrep -a qemu-system | cut -d' ' -f1-2 >out/qemu-after.txt || true
sha256sum -c out/sample.sha256 >out/sample-verify.txt
