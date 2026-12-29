#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-07/out/commands.sh'
# Reproduce on the same host and sample, writing a separate replay directory.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-07"
B=$PWD
O=$B/out
W=$B/_work
P=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -c 0
S=$O
sha256sum -c "$S/sample.sha256"
O="$S/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O"
cp "$S"/{mkcpio.py,run_vm.py,guest-init.sh,observe.sh,observe-serial.sh} "$O/"
echo "Logs: $O"
check_and_clean() {
  cd "$B"
  local matches
  if matches=$(pgrep -a qemu-system | grep -F "$W/"); then
    printf 'QEMU still using workspace, keeping _work\n%s\n' "$matches" >&2
    return 1
  fi
  [ "$W" = "$HOME/lab_runs/B08-07/_work" ] || return 1
  rm -rf -- "$W"
  {
    date -Is
    sha256sum -c "$O/sample.sha256"
    test ! -e "$W" && echo "_work absent"
    echo "pgrep -a qemu-system | grep -F '$W/'"
    if pgrep -a qemu-system | grep -F "$W/"; then return 1; else echo '0 matching VMs'; fi
    for d in "$O/baseline" "$O" "$O/io-test"; do
      if [ -f "$d/host_port.txt" ]; then
        port=$(cat "$d/host_port.txt")
        echo "ss -H -lnt sport = $port"
        ss -H -lnt sport = "$port"
      fi
    done
  } > "$O/cleanup.txt" 2>&1
}
# 1. Inspect and unpack the ZIP. Preserve an existing _work, if any.
mkdir -p "$O"
mkdir "$W"
trap check_and_clean EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
date -Is > "$O/start.txt"
sha256sum sample.fw > "$O/sample.sha256"
unzip -o sample.fw -d "$W/archive" > "$O/unzip.log"
D=$W/archive/digicap.dav
{ file sample.fw "$D"; unzip -l sample.fw; cat "$W"/archive/*.txt; echo; od -Ax -tx1z -N 256 "$D"; } > "$O/archive.txt"
HOME="$W" binwalk "$D" > "$O/binwalk.log" 2>&1 || echo "binwalk status $?" >> "$O/binwalk.log"
# 2. Carve plain gzip streams and the zImage. Parse Minix V1 without a host mount.
mkdir "$W/parts"
"$P" - "$D" "$W/parts" "$O/binwalk.log" <<'PY' > "$O/carve.log"
from pathlib import Path
import sys,zlib,re
src,dest,log=map(Path,sys.argv[1:])
data=src.read_bytes()
for i in map(int,re.findall(r'^(\d+)\s+0x\w+\s+gzip compressed',log.read_text(),re.M)):
    g=zlib.decompressobj(31)
    d=g.decompress(data[i:],128*1024**2)
    assert g.eof
    end=len(data)-len(g.unused_data)
    print(i, end, end-i, len(d), repr(d[:70]))
    (dest/str(i)).write_bytes(d)
(dest/'zImage').write_bytes(data[5072603:5072603+2571496])
PY
file "$W"/parts/* >> "$O/carve.log"
R=$W/rootfs
mkdir "$R"
"$P" - "$W/parts/9145358" "$R" <<'PY' > "$O/minix.txt"
import struct,stat,sys,os,math
from pathlib import Path
img=Path(sys.argv[1]).read_bytes()
root=Path(sys.argv[2])
ninodes,nzones,imap,zmap,first,shift,maximum,magic,state=struct.unpack_from('<6HI2H',img,1024)
assert (magic,shift)==(0x138f,0) and len(img)==nzones*1024
print('Minix V1 30-char names, 1 KiB zones',ninodes,nzones,first)
def block(n):
    assert n==0 or first<=n<nzones
    return img[n*1024:n*1024+1024] if n else bytes(1024)
def indirect(n):
    return struct.unpack('<512H',block(n))
def blocks(z,n):
    yield from z[:7]
    if n>7: yield from indirect(z[7])
    if n>519:
        for x in indirect(z[8]): yield from indirect(x)
def walk(num,p):
    assert 1<=num<=ninodes
    mode,uid,size,mtime,gid,links,*z=struct.unpack_from('<HHIIBB9H',img,(2+imap+zmap)*1024+(num-1)*32)
    assert size<=len(img) and not p.is_symlink() and not p.exists()
    n=(size+1023)//1024
    data=b''.join(block(b) for i,b in zip(range(n),blocks(z,n)))[:size]
    assert len(data)==size
    print(num,stat.filemode(mode),uid,gid,size,p.relative_to(root),end=' ')
    if stat.S_ISDIR(mode):
        print()
        p.mkdir()
        for child,s in struct.iter_unpack('<H30s',data):
            name=os.fsdecode(s.split(b'\0')[0])
            if child and name not in ['.','..']:
                assert name and '/' not in name
                walk(child,p/name)
    elif stat.S_ISREG(mode):
        print()
        p.write_bytes(data)
        p.chmod((mode&0o755)|0o600)
    elif stat.S_ISLNK(mode):
        print('->',os.fsdecode(data))
        p.symlink_to(os.fsdecode(data))
    else:
        print('metadata only',z[0]>>8,z[0]&255)
walk(1,root/'fs')
PY
R=$R/fs
# 3. Assemble the application payload and record the inventory.
"$P" - "$D" "$R" "$W/parts" <<'PY' > "$O/overlay.txt"
from pathlib import Path
import sys,tarfile
src,root,parts=map(Path,sys.argv[1:])
d=src.read_bytes()
hik=root/'home/hik'
for name,i,j in [
 ('hicore.tar.gz',1076,5072539),('app.tar.gz',7644099,9138210),
 ('dvrCmd.tar.gz',9138210,9145358),('webs.tar.gz',11731527,13690317),
 ('logo.tar.gz',13690317,13710690),('vps_logo.bin',9957669,10049097),
 ('cmemdrv.ko',10049097,10083651),('mcasp.ko',10083651,10112394),
 ('start.sh',10112394,10113354),('lorex_tunnel',10385130,10564262),
 ('start_tunnel.sh',10564262,10566175),('tunnelStart',10566175,10571635),
 ('ntfs-3g',10571635,10930247)]:
    f=hik/name
    print(i,j,j-i,'/home/hik/'+name,'(inferred from content and startup script)')
    f.write_bytes(d[i:j])
    if name.endswith('.sh') or name in ('lorex_tunnel','tunnelStart','ntfs-3g'): f.chmod(0o755)
    if name.endswith('.gz'):
        with tarfile.open(f,'r:gz') as t:
            t.extractall(root/('opt' if i==9138210 else 'home/app'),filter='data')
PY
{
  cat "$O/archive.txt" "$O/carve.log" "$O/overlay.txt"
  echo '== Executables and kernel modules =='
  (cd "$R"
   for f in home/app/hicore bin/busybox home/app/pppoed home/app/iscsi/iscsid home/hik/{cmemdrv.ko,mcasp.ko,tunnelStart,lorex_tunnel,ntfs-3g} opt/dvrCmd/dvrtools; do
     file "$f"
     readelf -h "$f"
     readelf -d "$f" | grep NEEDED || :
     readelf -A "$f" | grep -E 'CPU_|Tag_ABI_VFP|Tag_FP_arch' || :
   done
   echo '== Assembled rootfs (relative paths, host staging modes) =='
   LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  )
  echo '== Minix v1 original entries including device numbers =='
  cat "$O/minix.txt"
} > "$O/layout.txt" 2>&1
(cd "$R"; for i in etc/inittab etc/init.d/rcS etc/S_udev etc/inetd.conf home/hik/start.sh; do echo "==== $i ===="; cat "$i"; done) > "$O/startup.txt"
# 4. Use the supplied probe first. On early return its JSON is stdout only.
(
 cd ~/IotAgentQemu
 "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --help > "$O/help.txt" 2>&1
 status=0
 "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || status=$?
 echo "$status" > "$O/boot.exit"
 if [ ! -s "$O/boot.json" ]; then
   "$P" -m json.tool "$O/boot.log" > "$W/early.json" && cp "$O/boot.log" "$O/boot.json"
 fi
)
grep -q '"outcome": "NoWebDaemon"' "$O/boot.json" || { cat "$O/boot.log"; exit 1; }
# 5. Test the original kernel and ramdisk, bounded, with no networking.
K=$HOME/datasets/kernels/arm_virt
V=$K/vmlinuz-6.1.0-50-armmp
{
  date -Is
  qemu-system-arm --version
  file "$V" "$W/parts/zImage"
  sha256sum "$V" "$W/parts/zImage" "$R/bin/busybox" "$R/home/app/hicore" "$B/emu_boot_probe.py"
  strings "$W/parts/5089095" | grep -Ei 'Linux version |TI(81|DM81).*([Ee][Vv][Mm]|board)|ti81xx_register_mcasp|^TI81|^DM81' | head -40 || :
  for m in "$R"/home/hik/*.ko; do strings "$m" | grep '^vermagic='; done
  grep -E 'CONFIG_(BLK_DEV_INITRD|AEABI|KUSER_HELPERS|VIRTIO_MMIO|VIRTIO_NET|JFFS2_FS|DEVTMPFS|MINIX_FS)=' "$K"/config-6.1.0-50-armmp
  qemu-system-arm -machine help
} > "$O/platform.txt"
dd if="$D" of="$W/initrd.gz" bs=1M iflag=skip_bytes,count_bytes skip=9145358 count=764115 status=none
rc=0
timeout --kill-after=3s 14s qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 768M -smp 1 -accel tcg -nodefaults -display none -monitor none -no-reboot -serial stdio -nic none -kernel "$W/parts/zImage" -initrd "$W/initrd.gz" -append "console=ttyAMA0,115200 earlycon=pl011,0x09000000 root=/dev/ram0 rw init=/bin/init loglevel=8 panic=-1" -pidfile "$W/original.pid" < /dev/null > "$O/console-original.log" 2> "$O/qemu-original.log" || rc=$?
echo "$rc" > "$O/original.exit"
if pgrep -a qemu-system | grep -F "$W/"; then echo 'A previous instance is still running' >&2; exit 1; fi
# 6. ARM virt, original BusyBox init, inittab, rcS and /home/hik/start.sh.
mkdir -p "$W/lab"
cp "$O/guest-init.sh" "$W/lab/init"
cp "$O/observe.sh" "$W/lab/observe"
chmod 755 "$W/lab/init" "$W/lab/observe"
"$P" "$O/mkcpio.py" "$R" "$K/modules" "$W/lab" > "$W/virt.cpio"
cpio -itv < "$W/virt.cpio" > "$O/cpio.log" 2>&1
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
"$P" "$O/run_vm.py" "$W" "$O" "$V" > "$O/run.log" 2>&1
mkdir -p "$O/baseline"
for f in console.log run.log probes.txt netstat.txt host-ss.txt qemu.log host_port.txt cpio.log; do mv "$O/$f" "$O/baseline/$f"; done
# 7. Repeat with serial redirection and process exit logging in the guest copy only.
cp "$O/observe-serial.sh" "$W/lab/observe"
chmod 755 "$W/lab/observe"
"$P" "$O/mkcpio.py" "$R" "$K/modules" "$W/lab" trace > "$W/virt.cpio"
cpio -itv < "$W/virt.cpio" > "$O/cpio.log" 2>&1
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
"$P" "$O/run_vm.py" "$W" "$O" "$V" > "$O/run.log" 2>&1
# 8. Separate hardware diagnostic. A null node cannot emulate the TI board.
mkdir -p "$O/io-test"
"$P" "$O/mkcpio.py" "$R" "$K/modules" "$W/lab" io-test > "$W/virt.cpio"
cpio -itv < "$W/virt.cpio" > "$O/io-test/cpio.log" 2>&1
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
"$P" "$O/run_vm.py" "$W" "$O/io-test" "$V" > "$O/io-test/run.log" 2>&1
# The EXIT trap checks the VM list, removes this run's _work and verifies the sample.

