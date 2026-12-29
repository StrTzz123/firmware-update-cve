#!/usr/bin/env bash
# Run on Tsinghua. From client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-13/out/commands.sh'
# Fresh replay directory keeps the recorded run intact. Default skips redundant
# negative controls. Set FULL=1 to repeat all CPU and stock kernel trials.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B08-13
export LAB="$PWD" W="$PWD/_work" SRC="$PWD/out" PYTHONDONTWRITEBYTECODE=1
test ! -L "$SRC"
sha256sum -c "$SRC/sample.sha256"
export KDIR="$HOME/datasets/kernels/arm_virt"
export KERNEL="$KDIR/vmlinuz-6.1.0-50-armmp"
check_idle() {
  if pgrep -a qemu-system | grep -F "$LAB/"; then
    echo 'An existing VM is using this workspace. Aborting.' >&2
    exit 1
  fi
}
check_idle
mkdir "$W"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" GOCACHE="$W/go-build" GOPATH="$W/go" GOTELEMETRY=off
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
ulimit -c 0
O=$(mktemp -d "$SRC/replay-XXXXXXXX")
export O
echo "Output directory $O"
cleanup() {
 cd "$LAB"
 if pgrep -a qemu-system | grep -F "$LAB/"; then
   echo 'VM still using workspace, keeping _work' >&2
   return 1
 fi
 test "$W" = "$LAB/_work" && rm -rf -- "$W"
 sha256sum -c "$O/sample.sha256" >"$O/cleanup.txt"
 { pgrep -a qemu-system | awk -v prefix="$LAB/" 'index($0,prefix) {print; count++} END {printf "QEMU processes referring to %s: %d\n",prefix,count+0}' || :; } >>"$O/cleanup.txt"
 date -Is >>"$O/cleanup.txt"
}
trap cleanup EXIT
~/.conda/envs/iotverify/bin/python emu_boot_probe.py --help > "$O/usage.txt"
date -Is > "$O/start.txt"
sha256sum sample.fw > "$O/sample.sha256"
{
file sample.fw
cat "$O/sample.sha256"
unzip -l sample.fw
unzip -o sample.fw -d "$W"
file "$W"/*
od -Ax -tx1z -N 512 "$W"/NVS4*.paks
HOME="$W" binwalk "$W"/NVS4*.paks
} > "$O/layout.txt" 2>&1
python - <<'PY' >>$O/layout.txt
from pathlib import Path
import struct,hashlib
w=Path('_work')
b=next(w.glob('NVS4*.paks')).read_bytes()
assert b[:4]==b'SKAP' and len(b)==struct.unpack_from('<I',b,8)[0]
print('board',b[28:60].split(b'\0')[0], 'version',b[60:92].split(b'\0')[0])
pos=104
for name in ['loader','fdt','uboot','kernel','fs','app','logo']:
    assert b[pos:pos+4]==b'SGMI' and b[pos+8:pos+40].split(b'\0')[0].decode()==name
    size,flash,capacity=struct.unpack_from('<III',b,pos+72)
    off=pos+88
    data=b[off:off+size]
    assert len(data)==size and size<=capacity
    print(f'{name:8} offset=0x{off:08x} size={size:9} flash=0x{flash:08x} capacity=0x{capacity:08x} sha256={hashlib.sha256(data).hexdigest()}')
    (w/(name+'.img')).write_bytes(data)
    pos=off+size
assert pos==len(b)
PY
file _work/*.img >>$O/layout.txt
for part in fs app; do
  ubireader_display_info "_work/$part.img" >>$O/layout.txt 2>&1
  status=0
  ubireader_extract_files -o "_work/$part" "_work/$part.img" >"$O/extract-$part.log" 2>&1 || status=$?
  echo "ubireader_extract_files $part status=$status" >>$O/layout.txt
  if [ "$part" = fs ]; then test "$status" = 0; fi
done
ubireader_extract_images -o _work/vol _work/app.img
file _work/vol/*/* >>$O/layout.txt
export ROOTFS="$W/fs/341990191/rootfs"
rmdir "$ROOTFS/mnt/app"
unsquashfs -p 3 -no-progress -d "$ROOTFS/mnt/app" "$W"/vol/app.img/*ubifs >$O/unsquashfs.log 2>&1
# Read UBIFS modes again under the current uid. No chown or device creation.
python - <<'PY' >$O/fs-modes.log 2>&1
import os,sys,stat
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main
tmp=Path('_work/modes/341990191/rootfs').absolute()
root=Path(os.environ['ROOTFS'])
def record(name,inode):
    p=root/Path(name).absolute().relative_to(tmp)
    m=inode['ino'].mode
    if not (stat.S_ISDIR(m) or stat.S_ISREG(m)): return
    assert not p.is_symlink() and p.resolve().is_relative_to(root)
    p.chmod(m & 0o755)
    print(oct(m & 0o777),p.relative_to(root))
output._set_file_timestamps=record
sys.argv=['ubireader_extract_files','-o','_work/modes','_work/fs.img']
main()
PY
test -x "$ROOTFS/bin/busybox"
test -x "$ROOTFS/etc/init.d/rcS"
(
 cd "$ROOTFS"
 printf '\n# ELF headers and dependencies\n'
 file init sbin/init
 for f in bin/busybox usr/bin/dvr_demon mnt/app/{do_before_app,router,device,recorder,netclient,netserver,nginx,spawn-fcgi,cgiserver.cgi,upgrade,update,rtsp,onvif,play}; do
   file "$f"
   readelf -h "$f"
   readelf -d "$f" | grep NEEDED || true
 done
 printf '\n# Extracted rootfs with app at /mnt/app, before lab instrumentation (mode on host, size, path, link)\n'
 find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
) >>$O/layout.txt 2>&1
(
 cd "$ROOTFS"
 echo '# ARM attributes'
 for f in bin/busybox mnt/app/{do_before_app,router,libbase.so,nginx,cgiserver.cgi,upgrade,netserver}; do echo "$f"; readelf -A "$f"; done
 echo '# Selected board DTB strings'
 strings "$W/fdt.img" | grep -iE '^arm,cortex|^nvt,.*(nvr|51103)|^novatek,' | head -18 || :
) >>$O/layout.txt
# Initial invocation was run in ~/IotAgentQemu with O=~/lab_runs/B08-13/out:
# ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-13/emu_boot_probe.py --rootfs "$ROOTFS" --probe "GET /" --json ~/lab_runs/B08-13/out/boot.json > ~/lab_runs/B08-13/out/boot.log 2>&1
# On replay use O below to preserve the original JSON. The observer only examines this case's QEMU.
check_idle
(
 cd ~/IotAgentQemu
 ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-13/emu_boot_probe.py --rootfs "$ROOTFS" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1
) &
probe_pid=$!
while kill -0 "$probe_pid" 2>/dev/null; do
 if pgrep -a qemu-system | grep -F "$TMPDIR/mvp_microvm_" >"$O/harness-live.txt"; then
   p=$(sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:80,.*/\1/p' "$O/harness-live.txt")
   sleep 18
   if [[ "$p" =~ ^[0-9]+$ ]] && pgrep -a qemu-system | grep -F "$TMPDIR/mvp_microvm_" | grep -qF "127.0.0.1:$p-"; then
     curl -q --noproxy '*' -i -sS --max-time 5 -H 'Host: 192.168.0.1' "http://127.0.0.1:$p/" >"$O/harness-curl.txt" 2>&1 || :
   fi
   break
 fi
 sleep 1
done
rc=0
wait "$probe_pid" || rc=$?
echo "$rc" >"$O/boot.exit"
cat "$O/boot.log"
check_idle
export KDIR="$HOME/datasets/kernels/arm_virt"
export KERNEL="$KDIR/vmlinuz-6.1.0-50-armmp"
{
 date -Is
 uname -srm
 qemu-system-arm --version
 qemu-system-arm -machine help | grep -Ei 'nvt|nova|51103|^virt ' || true
 sha256sum "$KERNEL" "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console,virtio-rng}.ko
 sha256sum emu_boot_probe.py
 cat "$ROOTFS/mnt/app/version.json"
 printf '\nFirmware index.html -> '; readlink "$ROOTFS/mnt/app/www/index.html"
 (cd "$ROOTFS/mnt/app" && sha256sum nginx www/index.html.org cgiserver.cgi upgrade)
} >$O/environment.txt
dd if="$W/kernel.img" of="$W/zImage" bs=64 skip=1 status=none
file "$W/zImage" >>$O/environment.txt
# Root ownership applies inside the guest archive only. Make once and append
# a separate cpio archive for lab scripts and matching virtio modules.
( cd "$ROOTFS"; find . -print0 | LC_ALL=C sort -z | cpio -0 -o -H newc --owner=0:0 >"$W/rootfs.cpio" ) 2>$O/cpio.log
mkdir -p "$W/overlay/lab"
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console,virtio-rng}.ko "$W/overlay/lab/"
qemu-system-aarch64 --version >>"$O/environment.txt"
qemu-system-arm -cpu help >"$O/arm-cpus.txt"
pack_overlay() {
 cp "$SRC/guest-start${1:-}.sh" "$W/overlay/lab/start"
 cp "$SRC/guest-observe${2:-}.sh" "$W/overlay/lab/observe"
 chmod 755 "$W/overlay/lab/"{start,observe}
 ( cd "$W/overlay"; find lab -print0 | LC_ALL=C sort -z | cpio -0 -o -H newc --owner=0:0 >"$W/overlay.cpio" ) 2>>"$O/cpio.log"
 cat "$W/rootfs.cpio" "$W/overlay.cpio" >"$W/boot.cpio"
}
if [ "${FULL:-0}" = 1 ]; then
check_idle
# Test unmodified vendor ARM zImage on virt using the machine's generated DTB.
rc=0
timeout -k 3s 15s qemu-system-arm -name B08-13-stock -machine virt,highmem=off -cpu cortex-a15 -accel tcg -smp 2 -m 768M -nodefaults -display none -no-reboot -monitor none -nic none -serial "file:$O/stock-console.log" -kernel "$W/zImage" -initrd "$W/rootfs.cpio" -append "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x9000000 rdinit=/init loglevel=8 panic=-1" -pidfile "$W/stock.pid" </dev/null >$O/stock-qemu.log 2>&1 || rc=$?
echo "$rc" >$O/stock.exit
check_idle
pack_overlay -a15 -v8
check_idle
python "$SRC/run_vm-a15.py" baseline &
runner=$!
sleep 40
p=$(python -c "import json;print(json.load(open(\"$O/baseline/result.json\"))['forwards']['80'])")
if pgrep -a qemu-system | grep -F "$W/boot.cpio" | grep -q "127.0.0.1:$p-"; then
  curl -q --noproxy '*' -isS --max-time 5 -H 'Host: 192.168.76.10' "http://127.0.0.1:$p/" >$O/baseline/manual-curl.txt 2>&1 || true
fi
sleep 23
python - <<'PY'
import os,json,signal,pathlib
pid=json.load(open(os.environ['O']+"/baseline/result.json"))['pid']
try:
 argv=pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
 if b'B08-13-baseline' in argv and (os.environ['W']+'/boot.cpio').encode() in argv:
    os.kill(pid,signal.SIGTERM)
except FileNotFoundError: pass
PY
wait "$runner"
check_idle
# Test unmodified vendor ARM zImage on virt using the machine's generated DTB.
rc=0
timeout -k 3s 18s qemu-system-aarch64 -name B08-13-stock-a53 -machine virt,highmem=off -cpu cortex-a53,aarch64=off -accel tcg -smp 2 -m 768M -nodefaults -display none -no-reboot -monitor none -nic none -serial "file:$O/stock-a53-console.log" -kernel "$W/zImage" -initrd "$W/rootfs.cpio" -append "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x9000000 rdinit=/init loglevel=8 panic=-1" -pidfile "$W/stock-a53.pid" </dev/null >$O/stock-a53-qemu.log 2>&1 || rc=$?
echo "$rc" >$O/stock-a53.exit
check_idle
pack_overlay -v8 -v8
check_idle
python "$SRC/run_vm.py" a53
check_idle
# Test unmodified vendor ARM zImage on virt using the machine's generated DTB.
rc=0
timeout -k 3s 18s qemu-system-arm -name B08-13-stock-max -machine virt,highmem=off -cpu max -accel tcg -smp 2 -m 768M -nodefaults -display none -no-reboot -monitor none -nic none -serial "file:$O/stock-max-console.log" -kernel "$W/zImage" -initrd "$W/rootfs.cpio" -append "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x9000000 rdinit=/init loglevel=8 panic=-1" -pidfile "$W/stock-max.pid" </dev/null >$O/stock-max-qemu.log 2>&1 || rc=$?
echo "$rc" >$O/stock-max.exit
check_idle
python "$SRC/run_vm.py" armv8
check_idle
fi
# Compare the generated configuration with a separately rendered nginx template.
if [ "${FULL:-0}" = 1 ]; then
 pack_overlay '' -web
 check_idle
 python "$SRC/run_vm.py" web
 check_idle
fi
pack_overlay
check_idle
python "$SRC/run_vm.py" compat
check_idle
for log in console.log guest.log netstat.txt host-ss.txt probes.txt result.json; do
 cp "$O/compat/$log" "$O/$log"
done
python - <<'PY' > "$O/verify-http.txt"
from pathlib import Path
import json,os,hashlib
o=Path(os.environ["O"])
root=Path(os.environ["ROOTFS"])
d=hashlib.sha256
org=(root/'mnt/app/www/index.html.org').read_bytes()
print('index.html.org',len(org),d(org).hexdigest())
for fn in sorted(o.glob('*/*-http*.raw')):
 data=fn.read_bytes()
 if not data: continue
 h,sep,body=data.partition(b'\r\n\r\n')
 print(fn.relative_to(o),h.split(b'\r\n')[0].decode('latin1'),len(body),d(body).hexdigest(),'matches_index_html_org=',body==org)
PY
cat "$O/verify-http.txt"
{
 echo '# Selected serial lines only. See console.log for the unmodified stream.'
 grep -anE 'Linux version|Run /lab/start|^\[LAB\]|^Welcome to|^\[Start\]|ubiattach:|^mount: .*on /mnt/(app|para) |rtl_smi: version magic|invalid GPIO|vconfig: |spawn-fcgi:|run cgiserver ok|Power down' "$O/console.log" | cut -c1-260
 echo "# First occurrence of additional messages"
 for s in 'watchdog not enabled!' '/proc/linkstat/value' 'fatal error rpc_packet_get' 'bind interface failed.' 'mod:UPDM'; do
   grep -anFm1 "$s" "$O/console.log" | cut -c1-200 || true
 done
 echo '# Guest diagnostic lines'
 grep -anE '===|[.]\/upgrade|^nginx:|\[LAB\]|> /mnt/tmp/index|index cmp|http_flag|return 500|enable_https? |nginx: master' "$O/guest.log"
} > "$O/key-lines.txt"
