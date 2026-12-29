#!/usr/bin/env bash
# Build the RAM-only initramfs for the B15-17 full-system run: the three vendor filesystems at their
# firmware mount points (/ , /config, /customer) plus the default /userdata content, the virtio
# modules of the generic kernel, a small /init and the simple-framebuffer DTB that XGUI needs.
# usage: stage.sh <extracted trees dir with rootfs/ config/ customer/> <work dir> <out dir>
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
X="$(cd "$1" && pwd)"; W="$(cd "$2" && pwd)"; HERE="$(cd "$(dirname "$0")" && pwd)"
K="$HOME/datasets/kernels/arm_virt"
S="$W/stage"
rm -rf "$S"; mkdir -p "$S/lab"
cp -a "$X/rootfs/." "$S/"
mkdir -p "$S/config" "$S/customer" "$S/userdata"
cp -a "$X/config/." "$S/config/"
cp -a "$X/customer/." "$S/customer/"
cp -a "$X/customer/userdata/." "$S/userdata/"
for m in failover net_failover virtio_net virtio-rng virtio_mmio; do cp "$K/modules/$m.ko" "$S/lab/"; done
install -m 0755 "$HERE/init.sh" "$S/init"
( cd "$S" && { python3 -I - <<'NODES'
import stat, sys
for n, name, mode, major, minor in [(1,'dev',stat.S_IFDIR|0o755,0,0),
    (2,'dev/console',stat.S_IFCHR|0o600,5,1),(3,'dev/null',stat.S_IFCHR|0o666,1,3),
    (4,'TRAILER!!!',0,0,0)]:
    b=name.encode()+b'\0'
    fields=(n,mode,0,0,1,0,0,0,0,major,minor,len(b),0)
    rec=b'070701'+(''.join('%08x'%i for i in fields)).encode()+b
    sys.stdout.buffer.write(rec+b'\0'*(-len(rec)%4))
NODES
find . -xdev -print0 | LC_ALL=C sort -z | cpio --null --quiet -o --owner=0:0 -H newc; } | gzip -1n > "$W/virt.cpio.gz" )
ls -l "$W/virt.cpio.gz"
