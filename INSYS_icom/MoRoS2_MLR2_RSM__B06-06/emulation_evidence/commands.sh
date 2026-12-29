#!/usr/bin/env bash
# 在 Tsinghua 上用 bash ~/lab_runs/B06-06/out/commands.sh 重放。输出写回 out/。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-06"
export LAB="$PWD" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$LAB/_work/tmp" XDG_CACHE_HOME="$LAB/_work/cache" XDG_CONFIG_HOME="$LAB/_work/config"
if [ "${1:-}" = --quick ]; then exec bash out/replay.sh; fi
echo '7d721b432540c80ade798d8dab44343391f96d73aaf6d521c8053a1a8b503e08  sample.fw' | sha256sum -c -
mkdir _work
trap 'rm -rf -- "$LAB/_work"' EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" out
date -Is >out/start.txt
sha256sum sample.fw >out/sample.sha256
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu-before.txt || :
{ file sample.fw; cat out/sample.sha256; 7z l sample.fw; } >out/layout.txt
7z x -o_work/unpacked -y sample.fw >out/unpack.log 2>&1
find _work/unpacked -type f -exec file {} + >>out/layout.txt
for component in data system Monitoring; do
    input=( _work/unpacked/"${component}"_* )
    tail -c +65 "${input[0]}" >"_work/$component.img"
    file "_work/$component.img" >>out/layout.txt
    od -Ax -tx1z -N 96 "_work/$component.img" >>out/layout.txt
done
{ command -v fsck.cramfs cpio arm-linux-gnueabi-gcc arm-linux-gnueabihf-gcc || :; qemu-system-arm --version; ls -l ~/datasets/kernels; } >out/tools.txt 2>&1

unsquashfs -processors 2 -d _work/data _work/data.img >>out/unpack.log 2>&1
gzip -dc _work/system.img >_work/vmlinux
{ file _work/vmlinux; strings -a _work/vmlinux | grep -E '^Linux version |^Machine: |^Kernel command line: |^AT91|^IXP4|^INSYS|^Freescale|^AMCC|^Kirkwood|^S3C24|^Marvell|^i\.MX' || :
find _work/data -type f -exec file {} +
} >>out/layout.txt
python - <<'PY' >>out/layout.txt
from pathlib import Path
import re
v=Path('_work/vmlinux').read_bytes()
for marker in [b'070701',b'hsqs',b'\x1f\x8b\x08',b'\xfd7zXZ',b'\x5d\0\0\x80\0',b'IKCFG_ST',b'\x45\x3d\xcd\x28',b'BZh9',b'\x04\x22\x4d\x18']:
 print(marker,[hex(m.start()) for m in re.finditer(re.escape(marker), v)][:10])
PY
python - <<'PY' >>out/unpack.log
import lzma,zlib
from pathlib import Path
v=Path('_work/vmlinux').read_bytes()
cfg=zlib.decompress(v[v.index(b'IKCFG_ST')+8:],31)
Path('out/kernel-original.config').write_bytes(cfg)
for start in (0x2e188c,0x336668):
 try:
  dec=lzma.LZMADecompressor()
  data=dec.decompress(v[start:],max_length=128*1024*1024)
  print(hex(start),len(data),data[:80],dec.eof)
  if dec.eof: Path(f'_work/{start:x}.raw').write_bytes(data)
 except lzma.LZMAError as e: print(hex(start),e)
PY
grep -E '(^CONFIG_(ARCH_|MACH_|CPU_|ARM|AEABI|OABI|VFP|BLK_DEV_INITRD|INITRAMFS_|CMDLINE|SERIAL_|DEVTMPFS|BINFMT)|OABI_COMPAT)' out/kernel-original.config >out/kernel-summary.txt
grep -E 'AEABI|OABI|VFP|VIRTIO_MMIO|BINFMT_ELF|DEVTMPFS' ~/datasets/kernels/arm_virt/config-* >>out/tools.txt
cpio -itv <_work/336668.raw >out/rootfs-cpio.txt 2>>out/unpack.log
# Preserve original device metadata in the listing. Skip creating special nodes on the host.
python - <<'PY' >>out/unpack.log
from pathlib import Path
import stat,os
raw=Path('_work/336668.raw').read_bytes()
root=Path('_work/rootfs')
root.mkdir()
p=0
links={}
while p+110<=len(raw):
 assert raw[p:p+6]==b"070701"
 ino,mode,uid,gid,nlink,mt,size,ma,mi,ra,ri,nlen,crc=[int(raw[i:i+8],16) for i in range(p+6,p+110,8)]
 p+=110
 name=raw[p:p+nlen-1].decode()
 if name=='TRAILER!!!': break
 p=(p+nlen+3)&~3
 data=raw[p:p+size]
 p=(p+size+3)&~3
 f=root/name
 assert not Path(name).is_absolute() and '..' not in Path(name).parts
 assert not any(x.is_symlink() for x in [f,*f.parents])
 if stat.S_ISDIR(mode): f.mkdir(exist_ok=True)
 elif stat.S_ISLNK(mode): f.symlink_to(data.rstrip(b'\x00').decode())
 elif stat.S_ISREG(mode):
  key=(ma,mi,ino)
  if nlink>1 and key in links: os.link(links[key], f)
  else: f.touch(); links[key]=f
  if data: f.write_bytes(data)
  f.chmod(mode&0o777)
 else: print('guest node:',name,ra,ri)
PY
{ cat out/rootfs-cpio.txt; find _work/rootfs -type f -exec file {} +; } >>out/layout.txt
qemu-system-arm -machine help >out/machines.txt
for elf in _work/rootfs/{bin/busybox,usr/bin/thttpd,lib/ld-2.3.5.so,lib/libmoros.so} _work/data/{dnsmasq,stunnel}; do
 { echo "--- $elf"; file "$elf"; readelf -h "$elf"; readelf -l "$elf" | grep 'interpreter' || :; readelf -d "$elf" | grep NEEDED || :; } >>out/layout.txt
done
find _work/data -printf '%M %s %p -> %l\n' >>out/layout.txt
{ ls -l _work/rootfs/{init,usr/bin/startup_moros,usr/bin/check}; cat _work/rootfs/etc/inittab; } >>out/layout.txt

export GOCACHE="$LAB/_work/cache/go-build" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
probe_rc=0
( cd "$HOME/IotAgentQemu" &&
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-06/emu_boot_probe.py --rootfs "$LAB/_work/rootfs" --probe "GET /" --json ~/lab_runs/B06-06/out/boot.json
) >out/boot.log 2>&1 || probe_rc=$?
echo "$probe_rc" >out/boot.exit
# Early exits of the tool only emit JSON to stdout.
if [ "$probe_rc" -ne 0 ] && python -m json.tool out/boot.log >/dev/null 2>&1; then cp out/boot.log out/boot.json; fi
cat >out/pack.py <<'PY'
"""Combine original initramfs, /cramfs data tree and optional guest-only lab files."""
import os,stat,sys
from pathlib import Path
w=Path('_work')
raw=bytearray((w/'336668.raw').read_bytes())
idx=0
def record(name,mode,data=b'',major=0,minor=0):
    global idx
    idx+=1
    s=name.encode()+b'\0'
    fields=(idx,mode,0,0,1,0,len(data),0,0,major,minor,len(s),0)
    raw.extend(b'070701'+(''.join('%08x'%i for i in fields)).encode()+s)
    raw.extend(b'\0'*(-len(raw)%4))
    raw.extend(data)
    raw.extend(b'\0'*(-len(raw)%4))
def addtree(root,dst):
    for f in sorted(root.rglob('*')):
        mode=f.lstat().st_mode
        name=str(dst/f.relative_to(root))
        record(name,mode,os.readlink(f).encode() if f.is_symlink() else f.read_bytes() if f.is_file() else b'')
record('dev/console',stat.S_IFCHR|0o600,b'',5,1)
record('dev/null',stat.S_IFCHR|0o666,b'',1,3)
addtree(w/'data',Path('cramfs'))
if len(sys.argv)>2: addtree(Path(sys.argv[2]),Path('.'))
record('TRAILER!!!',0)
raw.extend(b'\0'*(-len(raw)%512))
Path(sys.argv[1]).write_bytes(raw)
PY
python out/pack.py _work/base.cpio
kernel_stock="$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
base_args=(-M virt,highmem=off -cpu cortex-a15 -accel tcg -m 256M -smp 1 -no-reboot -display none -monitor none -serial stdio)
rc=0
timeout -k 3 22 qemu-system-arm "${base_args[@]}" -nic none -kernel "$kernel_stock" -initrd _work/base.cpio -append 'console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=2' </dev/null >out/console-stock.log 2>&1 || rc=$?
echo "$rc" >out/stock.exit
mkdir -p _work/build
(
cd _work/build
curl -fLsS --retry 2 --max-time 240 -o src.tar.xz https://mirrors.tuna.tsinghua.edu.cn/kernel/v6.x/linux-6.1.149.tar.xz
echo 'c4e906b8d39a5866d25e06371d4de4454fbfaaeb67979a04e4137e807877be39  src.tar.xz' | sha256sum -c -
curl -fLsS --retry 2 --max-time 60 -o flex.deb https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/f/flex/flex_2.6.4-8.2_amd64.deb
echo 'da3fd55dbb6aff4f7b3187580813e0ef707d0c596402e37c8fd144df60003636  flex.deb' | sha256sum -c -
sha256sum flex.deb
dpkg-deb -x flex.deb flexpkg
) >out/fetch-tuna.log 2>&1
(
 cd _work/build
 tar -xJf src.tar.xz --exclude='*/Documentation/*' --exclude='*/tools/testing/*' --exclude='*/drivers/gpu/*.c' --exclude='*/drivers/gpu/*.h' --exclude='*/drivers/media/*.c' --exclude='*/drivers/media/*.h' --exclude='*/sound/*.c' --exclude='*/sound/*.h' --exclude='*/drivers/staging/*.c' --exclude='*/drivers/staging/*.h' --exclude='*/drivers/net/wireless/*.c' --exclude='*/drivers/net/wireless/*.h' --exclude='*/arch/*/boot/dts/*.dts*' --exclude='*/drivers/scsi/*.c' --exclude='*/drivers/scsi/*.h'
) >>out/fetch-tuna.log 2>&1
mkdir -p _work/observer/lab
curl -fsSL --max-time 60 --retry 2 'https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/b/busybox/busybox-static_1.35.0-4%2Bdeb12u1%2Bb1_armel.deb' -o _work/build/bb.deb
echo '061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  _work/build/bb.deb' | sha256sum -c -
dpkg-deb -x _work/build/bb.deb _work/build/bb
cp _work/build/bb/bin/busybox _work/observer/lab/busybox
{ sha256sum _work/build/bb.deb; file _work/observer/lab/busybox; } >out/observer.txt
cat >_work/observer/init-check <<'CHECK'
#!/lab/busybox sh
B=/lab/busybox
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
echo '--- Observer on stock kernel ---'
$B uname -a
echo '--- Firmware shell test ---'
$B timeout -s KILL 4 /bin/sh -c 'echo MoRoS-shell-OK; /bin/busybox uname -a'
echo "shell exit=$?"
$B ps
$B netstat -lntu
$B poweroff -f
CHECK
chmod +x _work/observer/init-check
python out/pack.py _work/check.cpio _work/observer
rc=0
timeout -k 3 16 qemu-system-arm "${base_args[@]}" -nic none -kernel "$kernel_stock" -initrd _work/check.cpio -append 'console=ttyAMA0,115200 rdinit=/init-check loglevel=7 panic=2' </dev/null >out/console-abi.log 2>&1 || rc=$?
echo "$rc" >out/abi.exit
(cd _work/build && tar -xJf src.tar.xz linux-6.1.149/Documentation/Kconfig)
src="$LAB/_work/build/linux-6.1.149"
(
cd "$src"
export PATH="$LAB/_work/build/flexpkg/usr/bin:/usr/bin:/bin:$PATH" ARCH=arm LLVM=1
for flag in MMU ARCH_MULTIPLATFORM ARCH_MULTI_V7 ARCH_VIRT ARM_PATCH_PHYS_VIRT ARM_THUMB ARM_ARCH_TIMER ARM_GIC USE_OF KUSER_HELPERS AEABI OABI_COMPAT FPE_NWFPE SWP_EMULATE VFP   PRINTK PRINTK_TIME EARLY_PRINTK TTY SERIAL_AMBA_PL011 SERIAL_AMBA_PL011_CONSOLE UNIX98_PTYS   BLK_DEV_INITRD RD_GZIP BINFMT_ELF BINFMT_SCRIPT COREDUMP PROC_FS PROC_SYSCTL SYSFS TMPFS SHMEM DEVTMPFS SYSCTL SYSCTL_SYSCALL KALLSYMS   POSIX_TIMERS SYSVIPC FUTEX EPOLL SIGNALFD TIMERFD EVENTFD AIO FILE_LOCKING FLOCK INOTIFY_USER MULTIUSER UID16 COMPAT_32BIT_TIME   NET INET IPV6 UNIX PACKET NETDEVICES NET_CORE VIRTIO_MENU VIRTIO_MMIO VIRTIO_NET BRIDGE VLAN_8021Q NET_SCHED   NETFILTER NETFILTER_ADVANCED NETFILTER_XTABLES IP_NF_IPTABLES IP_NF_FILTER IP6_NF_IPTABLES IP6_NF_FILTER NF_CONNTRACK NF_NAT IP_NF_NAT NETFILTER_XT_MATCH_STATE NETFILTER_XT_MATCH_MULTIPORT NETFILTER_XT_MATCH_TCPUDP NETFILTER_XT_MATCH_CONNTRACK   BLOCK BLK_DEV BLK_DEV_LOOP VIRTIO_BLK SQUASHFS SQUASHFS_XZ MTD MTD_BLOCK MTD_MTDRAM JFFS2_FS ZLIB_DEFLATE ZLIB_INFLATE DEBUG_FS   CONFIGFS_FS ARM_ATAG_DTB_COMPAT RANDOM_TRUST_CPU KERNEL_GZIP; do echo "CONFIG_$flag=y"; done >mini
make KCONFIG_ALLCONFIG=mini allnoconfig
cp .config "$LAB/out/kernel-virt.config"
grep -E '^CONFIG_(OABI_COMPAT|FPE_NWFPE|ARCH_VIRT|VIRTIO_NET|VIRTIO_MMIO|ARM_ARCH_TIMER|KUSER_HELPERS|BRIDGE|BINFMT_SCRIPT|SERIAL_AMBA_PL011_CONSOLE|AEABI|MMU|DEVTMPFS|HAVE_ARM_ARCH_TIMER|BLK_DEV_INITRD|FUTEX|INET|SYSFS)=' .config
grep -qx 'CONFIG_OABI_COMPAT=y' .config
) >out/configure.log 2>&1
(
 cd "$LAB/_work/build/linux-6.1.149"
 export PATH="$LAB/_work/build/flexpkg/usr/bin:/usr/bin:/bin:$PATH" ARCH=arm LLVM=1
 nice -n 10 make -j16 zImage
 cp arch/arm/boot/zImage "$LAB/_work/zImage"
 sha256sum "$LAB/_work/zImage"
) >out/build.log 2>&1
mkdir -p _work/observer/sbin
ln -s ../lab/busybox _work/observer/sbin/modprobe
python out/pack.py _work/check2.cpio _work/observer
rc=0
timeout -k 3 16 qemu-system-arm "${base_args[@]}" -nic none -kernel "$kernel_stock" -initrd _work/check2.cpio -append 'console=ttyAMA0,115200 rdinit=/init-check loglevel=7 panic=2' </dev/null >out/console-abi2.log 2>&1 || rc=$?
echo "$rc" >out/abi2.exit
(
 cd "$LAB/_work/build/linux-6.1.149"
 export PATH="$LAB/_work/build/flexpkg/usr/bin:/usr/bin:/bin:$PATH" ARCH=arm LLVM=1
 scripts/config -e MTD_CMDLINE_PARTS -e MISC_FILESYSTEMS -e SQUASHFS -e SQUASHFS_XZ -e JFFS2_FS -e JFFS2_ZLIB -e JFFS2_RTIME --set-val MTDRAM_TOTAL_SIZE 32768 --set-val MTDRAM_ERASE_SIZE 64 -e IKCONFIG -e IKCONFIG_PROC -e IKCONFIG -e NETFILTER_XT_TARGET_LOG -e NETFILTER_XT_MATCH_LIMIT -e NETFILTER_XT_MATCH_MAC -e NETFILTER_XT_TARGET_TCPMSS -e NETFILTER_XT_TARGET_REDIRECT -e NETFILTER_XT_TARGET_MASQUERADE -e IP_NF_TARGET_REJECT -e IP6_NF_TARGET_REJECT -e IP_NF_MANGLE -e IP6_NF_MANGLE -e NETFILTER_XT_MATCH_COMMENT -e NETFILTER_XT_MATCH_TCPMSS -e NETFILTER_XT_MATCH_IPRANGE -e NF_LOG_SYSLOG -e UNIX_DIAG -e INET_DIAG -e PACKET_DIAG -e RTC_CLASS -e RTC_DRV_PL031 -e RTC_INTF_DEV
 make olddefconfig
 cp .config "$LAB/out/kernel-flash.config"
 nice -n 10 make -j16 zImage
 cp arch/arm/boot/zImage "$LAB/_work/zImage-flash"
 sha256sum "$LAB/_work/zImage-flash"
) >out/build-flash.log 2>&1
for mode in check init; do
 if [ "$mode" = check ]; then initrd=_work/check2.cpio; rd=/init-check; else initrd=_work/base.cpio; rd=/init; fi
 rc=0
 timeout -k 3 18 qemu-system-arm "${base_args[@]}" -nic none -kernel _work/zImage -initrd "$initrd" -append "console=ttyAMA0,115200 rdinit=$rd loglevel=7 panic=2" </dev/null >"out/console-oabi-$mode.log" 2>&1 || rc=$?
 echo "$rc" >"out/oabi-$mode.exit"
done
mkdir -p _work/flash/lab
cp _work/observer/lab/busybox _work/flash/lab/
cp _work/data.img _work/flash/lab/data.sq
cp _work/unpacked/system_MoRoS_2.12.22 _work/flash/lab/system.uimg
# A simulated network identity, no real board data.
python - <<'PY'
from pathlib import Path
import struct,zlib
b=b'ethaddr=52:54:00:06:06:01\0eth1addr=52:54:00:06:06:02\0\0'.ljust(65532,b'\0')
Path('_work/flash/lab/env.bin').write_bytes(struct.pack('<I',zlib.crc32(b))+b)
PY
cat >out/init-lab.sh <<'INIT'
#!/lab/busybox sh
B=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mount -t devtmpfs devtmpfs /dev
echo '=== RAM flash and virtual NICs ==='
$B cat /proc/mtd
$B ip link
if [ ! -c /dev/mtd4 ]; then echo 'LAB: MTD layout missing'; $B poweroff -f; exit 1; fi
$B dd if=/lab/env.bin of=/dev/mtdblock1 bs=65536 seek=2 conv=notrunc
$B dd if=/lab/system.uimg of=/dev/mtdblock2 bs=65536
$B dd if=/lab/data.sq of=/dev/mtdblock3 bs=65536
$B sync
if $B mount -t jffs2 /dev/mtdblock4 /etc_flash; then
    $B cp -a /etc/. /etc_flash/
    $B sync
    $B umount /etc_flash
fi
echo '=== Starting firmware /init ==='
$B umount /dev
$B umount /sys
$B umount /proc
/lab/observe </dev/null >/dev/console 2>&1 &
exec /init
INIT
cat >out/observe.sh <<'OBS'
#!/lab/busybox sh
B=/lab/busybox
sample() {
    echo "=== OBS $1 ==="
    $B cat /proc/uptime
    $B cat /proc/mounts
    $B ip addr show
    $B ip route
    $B ps
    echo "--- NETSTAT $1 ---"
    $B netstat -lntup
    echo "--- END NETSTAT $1 ---"
    echo "=== END OBS $1 ==="
}
$B sleep 10
sample first
$B sleep 16
sample second
$B sleep 18
sample final
$B sleep 10
$B poweroff -f
OBS
cp out/init-lab.sh _work/flash/init-lab
cp out/observe.sh _work/flash/lab/observe
chmod 755 _work/flash/{init-lab,lab/observe}
python out/pack.py _work/flash.cpio _work/flash

cat >out/runvm.py <<'PY'
#!/usr/bin/env python3
"""One isolated TCG guest per invocation. Only the HTTP forward is exposed, on loopback."""
import os,signal,shlex,subprocess as sp,sys,time,socket,json,re,fcntl
from pathlib import Path
out=Path("out")/sys.argv[1]
out.mkdir(exist_ok=True)
lock=open('_work/qemu.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
parts='128k(reserved),512k(boot),4096k(system),3072k(cramfs),4096k(config),512k(oem),512k(data),1024k(swap),1024k(log),2048k(app),4096k(update),1024k(appvar),2048k(oldapp),512k(sandbase),512k(sanduser),512k(sandlog),-(rest)'
args='console=ttyAMA0,115200 rdinit=/init-lab loglevel=7 panic=2 "mtdparts=mtdram test device:'+parts+'"'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-smp','1','-m','256M','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel','_work/zImage-flash','-initrd','_work/flash.cpio','-append',args,
     '-netdev',f'user,id=lan,restrict=on,net=192.168.1.0/24,hostfwd=tcp:127.0.0.1:{port}-192.168.1.1:80','-device','virtio-net-device,netdev=lan,mac=52:54:00:06:06:01',
     '-netdev','user,id=wan,restrict=on,net=192.168.2.0/24','-device','virtio-net-device,netdev=wan,mac=52:54:00:06:06:02']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
info=dict(host_port=port,guest='192.168.1.1:80',probes=[])
def stop(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
console=out/'console.log'
start=time.monotonic()
with console.open('wb',buffering=0) as log,(out/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    info['pid']=p.pid
    try:
        seen=set()
        while p.poll() is None and time.monotonic()-start<85:
            time.sleep(.4)
            c=console.read_bytes()
            if b'Kernel panic' in c: continue
            for tag in ('first','second','final'):
                if tag in seen or f'=== END OBS {tag} ==='.encode() not in c: continue
                seen.add(tag)
                with (out/f'ss-host-{tag}.txt').open('wb') as f:
                    sp.run(['ss','-lntp','sport','=',str(port)],stdout=f,stderr=sp.STDOUT)
                curl=['curl','-q','--noproxy','*','--http1.1','--include','--raw','--silent','--show-error','--connect-timeout','2','--max-time','5','-H','Host: 192.168.1.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                resp=sp.run(curl,capture_output=True)
                (out/f'curl-{tag}.txt').write_bytes(resp.stdout)
                (out/f'curl-{tag}.stderr').write_bytes(resp.stderr)
                info['probes'].append(dict(tag=tag,cmd=shlex.join(curl),exit=resp.returncode,bytes=len(resp.stdout),status=resp.stdout.partition(b'\r\n')[0][:128].decode('latin1'),elapsed=round(time.monotonic()-start,3)))
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=4)
            except sp.TimeoutExpired: p.kill(); p.wait()
        info.update(qemu_exit=p.wait(),elapsed=round(time.monotonic()-start,2))
        (out/'run.json').write_text(json.dumps(info,indent=2)+'\n')
        data=console.read_bytes()
        for m in re.finditer(rb'--- NETSTAT (\w+) ---\r*\n(.*?)--- END NETSTAT \1 ---',data,re.S):
            (out/('netstat-'+m[1].decode()+'.txt')).write_bytes(m[2])
        print(info)
PY
python out/runvm.py flash1
test -f out/flash1/run.json
# QEMU virtio-mmio enumerates these two NICs in reverse device order.
cp out/runvm.py out/runvm-first.py
python - <<'PY'
from pathlib import Path
p=Path('out/runvm.py')
s=p.read_text()
i=s.index("     '-netdev',f'user,id=lan")
j=s.index("     '-netdev','user,id=wan",i)
k=s.index(']\n',j)
p.write_text(s[:i]+s[j:k]+',\n'+s[i:j].rstrip(',\n')+s[k:])
PY
cp out/observe.sh out/observe-first.sh
sed -i 's/netstat -lntup/netstat -lntu/' out/observe.sh
# Correlate sockets with processes using guest /proc. No extra network requests.
python - <<'PY'
from pathlib import Path
p=Path("out/observe.sh")
p.write_text(p.read_text().replace('    echo "=== END OBS $1 ==="', '''    echo "--- SOCKETS $1 ---"
    for tab in tcp tcp6 udp udp6; do echo "$tab"; $B cat /proc/net/$tab; done
    for d in /proc/[0-9]*/fd; do
        proc=${d%/fd}
        name=$($B cat "$proc/comm" 2>/dev/null)
        $B ls -l "$d" 2>/dev/null | $B awk -v title="$proc $name" '/socket:\\[/{ print title, $NF }'
    done
    echo "--- END SOCKETS $1 ---"
    echo "=== END OBS $1 ==="'''))
PY
cp out/observe.sh _work/flash/lab/observe
python out/pack.py _work/flash.cpio _work/flash
python out/runvm.py flash2
(
 cd "$LAB/_work/build/linux-6.1.149"
 export PATH="$LAB/_work/build/flexpkg/usr/bin:/usr/bin:/bin:$PATH" ARCH=arm LLVM=1
 scripts/config -e SYN_COOKIES -e UEVENT_HELPER -e DEBUG_USER -e CRAMFS -e CRAMFS_BLOCKDEV -e SERIAL_8250 -e SERIAL_8250_CONSOLE --set-val SERIAL_8250_NR_UARTS 4 --set-val SERIAL_8250_RUNTIME_UARTS 4
 make olddefconfig
 cp .config "$LAB/out/kernel-lab.config"
 nice -n 10 make -j16 zImage
 cp arch/arm/boot/zImage "$LAB/_work/zImage-lab"
 sha256sum "$LAB/_work/zImage-lab"
) >out/build-lab.log 2>&1
test -f out/flash2/run.json
# Reproduce HTTPS separately using a newly generated one-day local certificate.
(
 umask 077
 openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=localhost' -addext 'subjectAltName=IP:127.0.0.1,IP:192.168.1.1' -keyout _work/key.pem -out _work/cert.pem 2>out/test-cert.log
 openssl x509 -in _work/cert.pem -noout -subject -dates -fingerprint -sha256 >>out/test-cert.log
 cat _work/cert.pem _work/key.pem >_work/flash/lab/test.pem
)
sed '/if=\/lab\/data.sq/a $B dd if=/lab/test.pem of=/dev/mtdblock6 bs=4096' out/init-lab.sh >out/init-lab-tls.sh
cp out/init-lab-tls.sh _work/flash/init-lab
chmod 755 _work/flash/init-lab
python out/pack.py _work/tls.cpio _work/flash
cat >out/run-tls.py <<'PY'
#!/usr/bin/env python3
"""One isolated TCG guest per invocation. Only HTTP and HTTPS on loopback."""
import os,signal,shlex,subprocess as sp,sys,time,socket,json,re,fcntl
from pathlib import Path
out=Path("out")/sys.argv[1]
out.mkdir(exist_ok=True)
lock=open('_work/qemu.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
    with socket.socket() as t:
        t.bind(('127.0.0.1',0))
        tls=t.getsockname()[1]
parts='128k(reserved),512k(boot),4096k(system),3072k(cramfs),4096k(config),512k(oem),512k(data),1024k(swap),1024k(log),2048k(app),4096k(update),1024k(appvar),2048k(oldapp),512k(sandbase),512k(sanduser),512k(sandlog),-(rest)'
args='console=ttyAMA0,115200 rdinit=/init-lab loglevel=7 user_debug=8 panic=2 "mtdparts=mtdram test device:'+parts+'"'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-smp','1','-m','256M','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel','_work/zImage-lab','-initrd','_work/tls.cpio','-append',args,
     '-netdev','user,id=wan,restrict=on,net=192.168.2.0/24','-device','virtio-net-device,netdev=wan,mac=52:54:00:06:06:02',
     '-netdev',f'user,id=lan,restrict=on,net=192.168.1.0/24,hostfwd=tcp:127.0.0.1:{port}-192.168.1.1:80,hostfwd=tcp:127.0.0.1:{tls}-192.168.1.1:443','-device','virtio-net-device,netdev=lan,mac=52:54:00:06:06:01']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
info=dict(host_port=port,https_port=tls,guest='192.168.1.1:80,443',probes=[])
def stop(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
console=out/'console.log'
start=time.monotonic()
with console.open('wb',buffering=0) as log,(out/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    info['pid']=p.pid
    try:
        seen=set()
        while p.poll() is None and time.monotonic()-start<85:
            time.sleep(.4)
            c=console.read_bytes()
            if b'Kernel panic' in c: continue
            for tag in ('first','second','final'):
                if tag in seen or f'=== END OBS {tag} ==='.encode() not in c: continue
                seen.add(tag)
                with (out/f'ss-host-{tag}.txt').open('wb') as f:
                    sp.run(['ss','-lntp','sport','=',str(port)],stdout=f,stderr=sp.STDOUT)
                curl=['curl','-q','--noproxy','*','--http1.1','--include','--raw','--silent','--show-error','--connect-timeout','2','--max-time','5','-H','Host: 192.168.1.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                resp=sp.run(curl,capture_output=True)
                (out/f'curl-{tag}.txt').write_bytes(resp.stdout)
                (out/f'curl-{tag}.stderr').write_bytes(resp.stderr)
                info['probes'].append(dict(tag=tag,cmd=shlex.join(curl),exit=resp.returncode,bytes=len(resp.stdout),status=resp.stdout.partition(b'\r\n')[0][:128].decode('latin1'),elapsed=round(time.monotonic()-start,3)))
                with (out/f'ss-https-{tag}.txt').open('wb') as f:
                    sp.run(['ss','-lntp','sport','=',str(tls)],stdout=f,stderr=sp.STDOUT)
                curl=curl[:-1]+['--cacert','_work/cert.pem',f'https://127.0.0.1:{tls}/']
                resp=sp.run(curl,capture_output=True)
                (out/f'https-{tag}.txt').write_bytes(resp.stdout)
                (out/f'https-{tag}.stderr').write_bytes(resp.stderr)
                info['probes'].append(dict(tag='tls-'+tag,cmd=shlex.join(curl),exit=resp.returncode,bytes=len(resp.stdout),status=resp.stdout.partition(b'\r\n')[0][:128].decode('latin1'),elapsed=round(time.monotonic()-start,3)))
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=4)
            except sp.TimeoutExpired: p.kill(); p.wait()
        info.update(qemu_exit=p.wait(),elapsed=round(time.monotonic()-start,2))
        (out/'run.json').write_text(json.dumps(info,indent=2)+'\n')
        data=console.read_bytes()
        for m in re.finditer(rb'--- NETSTAT (\w+) ---\r*\n(.*?)--- END NETSTAT \1 ---',data,re.S):
            (out/('netstat-'+m[1].decode()+'.txt')).write_bytes(m[2])
        print(info)
PY
python out/run-tls.py tls
cp _work/zImage-lab out/zImage-lab
sha256sum out/zImage-lab >out/zImage-lab.sha256
cp out/flash2/console.log out/console.log
cp out/flash2/curl-final.txt out/probes.txt
cp out/flash2/netstat-final.txt out/netstat.txt
cp out/flash2/ss-host-final.txt out/ss-host.txt
cp out/tls/console.log out/console-tls.log
cp out/tls/netstat-final.txt out/netstat-tls.txt
cp out/tls/https-final.txt out/probes-https.txt
{ grep -E 'CONFIG_(ARCH_KS8695|CPU_ARM922T|CPU_32v4T|AEABI|FPE_NWFPE|INITRAMFS_COMPRESSION_XZ)' out/kernel-original.config
  echo '--- update components ---'
  cat _work/rootfs/usr/share/image-id _work/data/image-id
  tar -tvzf _work/rootfs/dev/dev.tar.gz
} >>out/layout.txt
{ echo '--- /etc/inittab and /etc/rc ---'
  cat _work/rootfs/etc/{inittab,rc}
  echo '--- /usr/bin/startup_moros (selected lines) ---'
  grep -nE '(part_config|part_cramfs|part_data|/etc_flash|boot_env|https|^io_handler|^mcip|brctl|ifconfig eth|start_daemons)' _work/rootfs/usr/bin/startup_moros
  echo '--- /etc/net ---'; cat _work/rootfs/etc/net
  echo '--- /etc/httpd (ports and local service flags only) ---'
  grep -E '^(THTTPD_PORT|THTTPD_SSL_PORT|HTTP_LOCAL|HTTPS_LOCAL)=' _work/rootfs/etc/httpd
  echo '--- /etc/stunnel.conf ---'; grep -E '^(cert|accept|connect)=|^\[https\]' _work/rootfs/etc/stunnel.conf
  echo '--- entry points ---'
  ls -l _work/rootfs/{init,usr/bin/thttpd,usr/bin/check,var/web/index.cgi,usr/bin/io_handler}
} >out/startup.txt
{ cpio --version | sed -n '1p'; python --version; clang --version; /usr/bin/ld.lld --version; openssl version; curl --version; } >>out/tools.txt
sha256sum -c out/sample.sha256 >out/integrity.txt
python - <<'PY'
from pathlib import Path
import json,re
o=Path('out')
report={'sample_sha256':(o/'sample.sha256').read_text().split()[0],'tool':json.loads((o/'boot.json').read_text()),'platform':'qemu-system-arm virt cortex-a15, Linux 6.1.149 OABI, synthetic RAM MTD, stock firmware /init','runs':{}}
for sub in ('flash1','flash2','tls'):
 d=o/sub
 r=json.loads((d/'run.json').read_text())
 logs=(d/'console.log').read_bytes()
 r['powerdown']=b'reboot: Power down' in logs
 r['test_certificate']=(sub=='tls')
 r['guest_netstat']=(d/'netstat-final.txt').read_text().splitlines() if sub!='flash1' else []
 r['guest_io_error']=b'Segmentation fault' in logs
 r['mounts']=[line.decode() for line in dict.fromkeys(logs.splitlines()) if line.startswith(b'/dev/part_')]
 r['log']=str(d/'console.log')
 report['runs'][sub]=r
(o/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
PY
# Retain only the PID and executable name of unrelated jobs.
{ date -Is; pgrep -a qemu-system | awk '{print $1,$2}' || :; } >out/qemu-after.txt
python - <<'PY' >>out/qemu-after.txt
import os,pathlib,subprocess,json
here=pathlib.Path.cwd()
q=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
mine=[]
for line in q.stdout.splitlines():
 pid=line.split()[0]
 try: d=pathlib.Path('/proc/'+pid+'/cwd').resolve(strict=True)
 except OSError: continue
 if d==here or here in d.parents or str(here)+'/' in line: mine.append(pid)
print('B06-06 live QEMU PIDs:',mine)
assert not mine
for folder in ('flash1','flash2','tls'):
 r=json.loads((here/'out'/folder/'run.json').read_text())
 print(folder,'pid',r['pid'],'wait return code',r['qemu_exit'])
 assert r['qemu_exit']==0
PY
rm -rf -- "$LAB/_work"
trap - EXIT
test ! -e _work
date -Is >out/end.txt
sha256sum -c out/sample.sha256 >>out/integrity.txt
