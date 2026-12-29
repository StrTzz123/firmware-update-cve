#!/usr/bin/env bash
# Run remotely with: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-01/out/commands.sh'
# Replays against this sample. Keep the original capture intact.
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-01"
umask 077
D=$PWD; W=$D/_work; O=$D/out
export TMPDIR=$W/tmp TEMP=$W/tmp TMP=$W/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONNOUSERSITE=1
ulimit -c 0

S=$D/out
sha256sum -c "$S/sample.sha256"
mkdir "$W" # refuse to overwrite an existing work directory
O=$(mktemp -d "$S/replay.XXXXXXXX")
export B09_OUTPUT="$O"
echo "Logs: $O"
cleanup_work() {
  pgrep -a qemu-system | cut -d' ' -f1-2 >"$O/qemu.after.txt" || :
  if pgrep -a qemu-system | grep -F -- "$W/" >"$O/qemu.ours.txt"; then
    echo 'A lab VM still has this directory open; retaining work area' >&2
    return 1
  fi
  if [ -d "$W/rootfs" ]; then
    find "$W/rootfs" -xdev -type d -exec chmod u+rwx {} \;
  fi
  rm -rf -- "$W"
  sha256sum -c "$S/sample.sha256" | tee "$O/integrity.txt"
}
trap cleanup_work EXIT
# Header, ext2, executables. Only touch the extracted host copy when normalizing modes.
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
sha256sum sample.fw >"$O"/sample.sha256
{ date -u; hostname; uname -msr; file sample.fw; cat "$O"/sample.sha256; head -c 96 sample.fw | od -Ax -tx1; } >"$O"/layout.txt
pgrep -a qemu-system | cut -d' ' -f1-2 >"$O"/qemu.before.txt || :
python - <<'PY' >>"$O"/layout.txt
from pathlib import Path
import struct,zlib
b=Path('sample.fw').read_bytes()
h=struct.unpack(">7I4B32s",b[:64])
print('uImage',h, 'header crc valid',zlib.crc32(b[:4]+bytes(4)+b[8:64])==h[1], 'payload crc valid',zlib.crc32(b[64:64+h[3]])==h[6])
sizes=[]
pos=64
while pos<64+4*32:
 n,=struct.unpack_from(">I",b,pos); pos+=4
 if not n:break
 sizes.append(n)
print(sizes)
for i,n in enumerate(sizes):
 assert pos+n<=64+h[3]
 print('component',i,'offset',pos,'bytes',n)
 Path('_work/uimage.%d'%i).write_bytes(b[pos:pos+n])
 pos+=(n+3)&~3
print('trailer length',len(b)-(64+h[3]))
PY
file _work/uimage.* >>"$O"/layout.txt
cat "$O"/layout.txt
gzip -dc _work/uimage.0 >_work/zImage
gzip -dc _work/uimage.1 >_work/ramdisk
file _work/{zImage,ramdisk} | tee -a "$O"/layout.txt
strings _work/uimage.2 | head -n 12 | tee -a "$O"/layout.txt
R=$W/rootfs
mkdir "$R"
/usr/sbin/debugfs -R "rdump / $R" _work/ramdisk >"$O"/extract.log 2>&1
find "$R" -xdev -type d -exec chmod u+rwx {} \;
{ echo; echo '=== Main programs in extracted rootfs ==='
  (cd "$R"
   for f in bin/busybox bin/init-arm bin/bash bin/server bin/wtinwcon bin/lt-httpd; do
     file "$f"; readelf -h "$f"; readelf -A "$f"; readelf -d "$f" | grep NEEDED || :
   done)
  echo; echo '=== File list directly from original ext2 ==='
  7z l _work/ramdisk
  echo; echo '=== Extracted copy, including symlink targets, directories made traversable by owner ==='
  (cd "$R"; LC_ALL=C find . -xdev -printf '%y %m %s %p %l\n' | LC_ALL=C sort)
} >>"$O"/layout.txt
rc=0
( cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$D/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 ) || rc=$?
echo "$rc" >"$O"/boot.exit
if [ ! -s "$O"/boot.json ]; then
  python -m json.tool "$O"/boot.log >/dev/null && cp "$O"/boot.log "$O"/boot.json
fi
cat "$O"/boot.log
{
  qemu-system-arm --version
  qemu-system-arm -machine help | grep -Ei 'virt |335|beagle|omap' || :
  python - <<'PY'
import zlib,re
b=open("_work/zImage","rb").read()
for sig in re.finditer(b'\x1f\x8b\x08',b):
 try:
  blob=zlib.decompress(b[sig.start():],31)
 except zlib.error:
  continue
 if len(blob)<1e6: continue
 print('Uncompressed kernel length',len(blob))
 m=re.search(b'Linux version [^\0\n]+',blob)
 if m: print(m[0].decode(errors='replace'))
 i=blob.find(b'IKCFG_ST\x1f\x8b\x08')
 print("Embedded kernel config position",i)
 if i!=-1:
  cfg=zlib.decompress(blob[i+8:],31).decode()
  print('\n'.join(l for l in cfg.splitlines() if re.search('ARCH_(MULTI|VIRT|OMAP)|SERIAL_AMBA|VIRTIO|RAM_SIZE|CONFIG_BLK_DEV_RAM=|EXT2_FS=|CONFIG_ARM_GIC=|CONFIG_BLK_DEV_INITRD|CONFIG_AM33',l)))
 break
PY
  grep -E 'CONFIG_(ARM_GIC|SERIAL_AMBA|VIRTIO|BLK_DEV_RAM|EXT2_FS|EXT4_FS|VFP|DEVTMPFS|HW_RANDOM_VIRTIO|TMPFS|BLK_DEV_INITRD)' "$HOME"/datasets/kernels/arm_virt/config-6.1.0-50-armmp
} | tee "$O"/kernel-check.txt
7z l -slt _work/ramdisk >_work/metadata
find "$R" -xdev -type f ! -readable -print -exec chmod u+r {} + >"$O"/host-read-fix.txt
# NoWebDaemon returns before the --json write. boot.json above is then verbatim stdout.

{
 echo '=== Startup paths (excerpts with source line numbers) ==='
 (cd "$R"
  grep -HnE '^(id:|si:|l3:)' etc/inittab
  ls -l sbin bin/init etc/rc3.d/S*
  grep -HnE 'small6_watchdog|wtifsmount|detectsw|/bin/login|/bin/server|ifconfig eth' etc/init.d/rmnologin
  grep -HnE 'ubiattach|mount -t ubifs' etc/init.d/wtifsmount.sh
  grep -Hn 'lt-httpd' etc/init.d/webs
  grep -HnE '^(#?Listen |DocumentRoot |\s*DirectoryIndex |ErrorLog )' usr/local/apache2/conf/httpd.conf
  sha256sum bin/init-arm bin/server bin/lt-httpd var/www/html/default.html)
 echo '=== Kernel / modules and tools ==='
 sha256sum "$HOME"/datasets/kernels/arm_virt/{vmlinuz-6.1.0-50-armmp,modules/{failover,net_failover,virtio_net,virtio_mmio,virtio-rng,virtio_console}.ko}
 sha256sum emu_boot_probe.py
 qemu-system-arm --version
 curl -q --version | head -1
 python --version
} >"$O/startup.txt"
python - <<'PY' >"$O/board-dtb.txt"
from pathlib import Path
import struct
b=Path('_work/uimage.2').read_bytes()
def u(i): return struct.unpack_from('>I',b,i)[0]
def s(i): return b[i:b.index(b'\x00',i)].decode()
i,st=u(8),u(12)
tree={}
path=[]
while i<len(b):
 tag=u(i);i+=4
 if tag==1:
  n=s(i); path.append(n);i=(i+len(n)+4)&~3
  tree[tuple(path)]={}
 elif tag==2:path.pop()
 elif tag==3:
  l=u(i);k=s(st+u(i+4));i+=8
  tree[tuple(path)][k]=b[i:i+l];i=(i+l+3)&~3
 elif tag==4:continue
 elif tag==9:break
 else:raise ValueError(tag)
for p,x in tree.items():
 if p[-1].startswith(('gpio@','gpmc@')):
  print('/'.join(p),x.get('compatible'))
  for j in range(2,len(p)+1):
   node=tree[p[:j]]
   for k in ('reg','ranges'):
    buf=node.get(k,b'')
    if buf: print(p[j-1],k,buf.hex(' ',4))
PY
# Run all attempts in order, or one named phase. No downloads or root needed.
case "${1:-all}" in
  all) phases="sysv services volatile registers gpio bus uart"; primary=uart ;;
  sysv|services|volatile|registers|gpio|bus|uart) phases="$1"; primary="$1" ;;
  *) echo 'Expected all, sysv, services, volatile, registers, gpio, bus or uart' >&2; exit 2 ;;
esac
for phase in $phases; do
  python "$S/build_initramfs.py" "$S/$phase" >>"$O/build.log" 2>&1
  python "$S/run_qemu.py" "$phase"
  cp "$S/$phase"/guest-*.sh "$O/$phase/"
done
for item in console.log guest.log netstat.txt probes.txt; do
  if [ -f "$O/$primary/$item" ]; then cp "$O/$primary/$item" "$O/$item"; fi
done
