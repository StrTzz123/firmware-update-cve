#!/usr/bin/env bash
set -eu
qemu-system-arm -machine help > "$OUT/machines.txt"
{
    date -Is
    qemu-system-arm -version
    cat "$HOME"/datasets/kernels/arm_virt/config-6.1.0-50-armmp | grep -E '^CONFIG_(AEABI|BLK_DEV_INITRD|DEVTMPFS|VIRTIO|VIRTIO_MMIO|VIRTIO_NET|NET_FAILOVER|FAILOVER|BINFMT_ELF|VFP|TMPFS|KUSER_HELPERS|COMPAT_32BIT_TIME|ARCH_VIRT|JFFS2_FS|MTD)='
    sha256sum "$WORK/firmware.zImage" "$HOME"/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
    python - <<'PY'
import zlib,re,struct
b=open('sample.fw','rb').read()
h=bytearray(b[0x80000:0x80040])
magic,hcrc,ts,n,addr,ep,dcrc=struct.unpack_from('>7I',h)
h[4:8]=bytes(4)
k=b[0x80040:0x80040+n]
print('uImage header CRC32 matches:',zlib.crc32(h)==hcrc,'data CRC32 matches:',zlib.crc32(k)==dcrc)
print('size',n,'load',hex(addr),'entry',hex(ep))
data=zlib.decompress(k[0x84694-0x80040:],31)
for x in re.findall(b'[ -~]{6,}',data):
    if x.startswith((b'Linux version ',b'arch/arm/mach-hi3516a',b'HI3516A',b'console=tty',b'mtdparts=')):
        print(x.decode()[:320])
PY
    cd "$WORK/rootfs"
    ls -l usr/sbin/httpd sbin/init bin/busybox home/lighttpd/sbin/lighttpd
    grep -vE '^(#|$)' etc/inittab
    cat etc/fstab
    grep -nE 'mount|init.d/|vhd_start' etc/init.d/rcS
    grep -nE 'load3516a|arm_version_file|upgrade|exit 0|net_command_main|httpauth|lighttpd|v600_hi3516a|deamon_9022|onvif' home/vhd_start.sh
    grep -E '^(var.server_root|server.document-root|include )' home/lighttpd/config/lighttpd.conf
    cat home/conf_backup/{port,https,system}.conf
    ls -l data
    ls -l home/arm_version_file || :
    sha256sum home/www/index.html home/vhd_start.sh home/lighttpd/sbin/lighttpd etc/init.d/rcS
} >"$OUT/board.txt" 2>&1
