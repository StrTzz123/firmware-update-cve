#!/usr/bin/env bash
set -euo pipefail
cd "$RUN"
{
  date -Is
  hostname
  uname -srmo
  "$PY" --version
  qemu-system-aarch64 --version
  sha256sum sample.fw emu_boot_probe.py "$W/Image" "$W/initramfs.cpio" "$W/nos"
  file "$W/rootfs/usr/local/lib/libsysrepo.so.5.6.38"
  readelf -d "$W/nos" | grep NEEDED
  echo '=== QEMU machines matching CN9130, Marvell, Armada or virt ==='
  qemu-system-aarch64 -machine help | grep -Ei 'marvell|armada|cn9130|^virt '
  echo '=== selected kernel settings ==='
  grep -E 'CONFIG_(INITRAMFS_SOURCE|MTD_CFI |MTD_SPI_NOR=|JFFS2_FS=|MMC_SDHCI_PCI |NET_VENDOR_MARVELL=|VIRTIO_NET |TUN=|SERIAL_8250_PCI=|SERIAL_AMBA_PL011=|ARCH_MVEBU=|MVPP2=|I2C_MV64XXX=)' "$O/kernel.config"
} >"$O/environment.txt"
"$PY" - <<'PY' >"$O/board.txt"
from pathlib import Path
import os,struct
b=next((Path(os.environ['W'])/'pkg').glob('*.img')).read_bytes()
offset=b.index(b'\xd0\x0d\xfe\xed',105481000)
n,st,strings=struct.unpack_from('>III',b,offset+4)
t=b[offset:offset+n]
print('Firmware DTB at offset',offset,'size',n)
print('Selected device tree properties')
def u(i): return struct.unpack_from('>I',t,i)[0]
def word(i): return t[i:t.index(0,i)].decode('ascii',errors='replace')
stack=[]
while st<n:
    op=u(st); st+=4
    if op==1:
        name=word(st)
        stack.append(name)
        st=(st+len(name)+4)&~3
    elif op==2: stack.pop()
    elif op==3:
        size=u(st); prop=word(strings+u(st+4)); st+=8
        data=t[st:st+size]; st=(st+size+3)&~3
        path='/'.join(stack) or '/'
        if prop in ('model','compatible','status','label') and (path=='/' or any(x in path.lower() for x in ('ethernet@','i2c@','cpld@','spi@','flash@','sdhci@','partition@'))):
            print(path,prop,data.rstrip(b'\x00').replace(b'\x00',b', ').decode('ascii',errors='replace'))
        if prop=='reg' and 'partition@' in path: print(path,prop,data.hex(' '))
    elif op==4: continue
    elif op==9: break
    else: raise ValueError(op)
PY
(
 cd "$W/rootfs"
 for f in init etc/systemd/system/dcn.service etc/init.sh usr/lib/systemd/system/nos.service etc/profile.d/dcn.sh usr/lib/systemd/system/telemetry.service etc/systemd/system/netconfd.service; do
   echo "=== /$f ==="
   grep -anE '(exec /sbin/init|ExecStart=|^After=|^Before=|^fs_mount |reboot$|mount .*failed|^ifconfig |/dev/mmcblk0p1|/dev/mtd1|webs.tar|^lzma -d|^insmod |^i2ctransfer|/nos($| )|/nos_console$|^sleep |count -le|LD_LIBRARY_PATH)' "$f" || :
 done
) | iconv -f GB18030 -t UTF-8 >"$O/boot-path.txt"
