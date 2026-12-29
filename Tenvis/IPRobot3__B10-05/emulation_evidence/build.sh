#!/usr/bin/env bash
set -euo pipefail
G=$PWD/_work/guest
K=$HOME/datasets/kernels/arm_virt
D=$G/mnt/mtd/ipc
mkdir -p "$G"/{bin,sbin,dev,proc,sys,run,tmp,var/{log,tmp,run},lib,etc,root,usr/{bin,sbin},lab}
cp -a _work/rootfs/mnt "$G/"
rm -f "$D/web/plugin.exe"
# No executable bit survives the missing central directory. Set it only on guest ELF and script files.
python - "$D" <<'PY'
import sys
from pathlib import Path
d=Path(sys.argv[1])
for f in [*d.glob('*'),*d.glob('conf/udhcpc/*')]:
    if f.is_file():
        with f.open('rb') as s: magic=s.read(4)
        if magic.startswith((b'#!',b'\x7fELF')): f.chmod(0o755)
PY
cp _work/runtime/bin/busybox "$G/bin/"
ln -sfn busybox "$G/bin/sh"
cp _work/runtime/lib/arm-linux-gnueabi/*.so.* _work/runtime/usr/lib/arm-linux-gnueabi/*.so.* "$G/lib/"
cp "$K"/modules/{virtio_mmio,virtio_net,virtio-rng,failover,net_failover}.ko "$G/lab/"
cp _work/runtime/usr/bin/strace "$G/lab/"
cp out/guest-init.sh "$G/init"
chmod 755 "$G/init"
printf '127.0.0.1 localhost\n' >"$G/etc/hosts"
printf 'hosts: files dns\n' >"$G/etc/nsswitch.conf"
printf 'root:x:0:0:root:/root:/bin/sh\n' >"$G/etc/passwd"
printf 'root:x:0:\n' >"$G/etc/group"
{
    qemu-system-arm --version
    sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$G"/lab/*.ko
    file "$G"/bin/busybox "$G"/lib/ld-linux.so.3 "$G"/lib/lib*.so.*
    echo 'Executable files in guest application tree'
    find "$D" -type f -perm -100 -printf '%P\n' | sort
} >"${B10_OUT:-$PWD/out}/runtime.txt"
(cd "$G" && find . -print0 | LC_ALL=C sort -z | cpio -o -0 --format=newc --owner=0:0 --quiet >../boot.cpio)
