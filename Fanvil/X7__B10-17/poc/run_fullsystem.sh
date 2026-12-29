#!/bin/bash
# Level-1 verification (full system): boot the vendor rootfs of the Fanvil X7 in qemu-system-arm, let the
# vendor rcS reach the recovery / POST branch (httpd -h /webroot -p 8080) and send the unauthenticated
# PoC requests from the host. One VM at a time; the driver terminates it in its finally block.
# usage: run_fullsystem.sh <extracted rootfs> <vendor .z> <work dir> <out dir>
#   <work dir> receives the initramfs and the forged test images, <out dir> the captured evidence.
set -eu
POC=$(cd "$(dirname "$0")" && pwd)
R=$(realpath "$1"); FW=$(realpath "$2"); W=$(realpath -m "$3"); OUT=$(realpath -m "$4")
KD=$HOME/datasets/kernels/arm_virt
mkdir -p "$W/ovl/etc/init.d" "$W/ovl/etc/rc.d" "$W/ovl/lab" "$W/img" "$OUT"
export PYTHONDONTWRITEBYTECODE=1

# lab overlay (nothing of the vendor tree is edited, later cpio entries just shadow three files):
#  - nvdata / userdata: tmpfs instead of JFFS2 on MTD partitions the VM does not have
#  - S034lab-post: sets /var/run/postdetect=1 exactly like etc/init.d/udev:24-25 after the 3 s key press
for f in nvdata userdata; do
  sed -E 's/^([[:space:]]*)mount -t jffs2 \$mtdblock /\1mount -t tmpfs tmpfs /' "$R/etc/init.d/$f" > "$W/ovl/etc/init.d/$f"
  chmod 755 "$W/ovl/etc/init.d/$f"
done
install -m 755 "$POC/S034lab-post" "$W/ovl/etc/rc.d/S034lab-post"
install -m 755 "$POC/lab-init" "$W/ovl/lab-init"
install -m 755 "$POC/observe" "$W/ovl/lab/observe"
for m in virtio_mmio failover net_failover virtio_net; do cp "$KD/modules/$m.ko" "$W/ovl/lab/"; done
DEVNODES=1 python3 -I "$POC/mkinitramfs.py" "$W/post.cpio" "$R" "$W/ovl"

# test images
python3 -I "$POC/zforge.py" forge "$FW" "$W/img/forged.z"
python3 -I "$POC/zforge.py" inner "$W/img/forged.z" "$W/img/forged_inner.bin" > /dev/null
python3 -I -c '
import sys
d = bytearray(open(sys.argv[1], "rb").read()); assert d[0x3c:0x40] == b"6926"; d[0x3c:0x40] = b"6927"
open(sys.argv[2], "wb").write(d)' "$FW" "$W/img/other_pid.z"
sed -e "s#@IMG@#$W/img#g" -e "s#@FW@#$FW#g" "$POC/plan_fullsystem.json" > "$W/plan.json"

# boot + probes
python3 -I "$POC/vm_poc.py" --tag poc --cpio "$W/post.cpio" --out "$OUT" --plan "$W/plan.json" \
  --console-cmds "$POC/console_cmds.txt" | tee "$OUT/driver.log"
python3 -I "$POC/make_transcript.py" "$OUT" "$POC/console_cmds.txt" > "$OUT/transcript.txt"
grep -q "PID not match (65656565)" "$OUT/transcript.txt"
grep -q "PID not match (54575055)" "$OUT/transcript.txt"
echo "transcript: $OUT/transcript.txt"
