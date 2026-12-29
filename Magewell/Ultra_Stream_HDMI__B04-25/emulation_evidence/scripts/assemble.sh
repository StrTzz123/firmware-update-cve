#!/bin/bash
source out/scripts/env.sh
if [[ ${1:-final} = early ]]; then S="$B/out/first-virt"; fi
mkdir -p "$W/add"/{etc/rcS.d,etc/rc5.d,lab}
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$W/add/lab/"
install -m 755 "$S/network.sh" "$W/add/etc/rcS.d/S01lab"
install -m 755 "$S/observe.sh" "$W/add/etc/rc5.d/S99zzobserve"
# Provide /dev/console in guest memory before BusyBox mounts devtmpfs, without mknod on host.
python - <<'PY'
import pathlib,struct,os
def entry(path,i,mode=0,major=0,minor=0):
    name=path.encode()+b'\0'
    h=[i,mode,0,0,1,0,0,0,0,major,minor,len(name),0]
    data=b'070701'+b''.join(b'%08x'%x for x in h)+name
    return data+b'\0'*(-len(data)%4)
data=entry("dev/console",1,0o020600,5,1)+entry("TRAILER!!!",2)
(pathlib.Path(os.environ['W'])/'console.cpio').write_bytes(data+b'\0'*(-len(data)%512))
PY
( cd "$W/add"; find lab etc/rcS.d/S01lab etc/rc5.d/S99zzobserve -print0 | cpio --null -o -H newc --owner=0:0 ) > "$W/extra.cpio"
cat "$W/e/ramdisk.cpio" "$W/console.cpio" "$W/extra.cpio" > "$W/run.cpio"
{
  echo '=== Rev E guest-only additions ==='
  cpio -itv --numeric-uid-gid < "$W/console.cpio"
  cpio -itv --numeric-uid-gid < "$W/extra.cpio"
  sha256sum "$K"/modules/virtio-rng.ko "$W"/{e/ramdisk,console,extra,run}.cpio
  echo '=== Overlay scripts ==='
  cat "$S/network.sh" "$S/observe.sh"
} >> "$O/layout.txt" 2>&1
