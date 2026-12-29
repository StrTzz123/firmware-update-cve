#!/usr/bin/env bash
# emu_vm.sh - Level 1 verification (full-system QEMU) for the Marshall/Lumens CV620
# unsigned-firmware finding.
#
# The unmodified vendor user space (Angstrom/eglibc 2.12, SysV init, runlevel 5 with the
# vendor daemons started by /etc/rcS.d/S99lumens.sh) boots as an initramfs on the
# Debian armmp kernel (qemu-system-arm -M virt, TCG). A lab script (guest_poc.sh) then
# exercises the vendor upload CGI and the vendor updater with the given images.
#
# usage: emu_vm.sh <vendor-rootfs> <lab-src-dir> <case-workdir> <name:image[:wait]> [...]
#   lab-src-dir: launch, mtdshim.so, kernel modules virtio_mmio.ko, failover.ko,
#                net_failover.ko, virtio_net.ko   (build: ./build_lab.sh <dir>)
#   The image file name must be the one the vendor CGI accepts ("VHB124" and ".bin"):
#   it is staged under /tmp/fwBin/<its own file name> exactly as on the camera.
set -u
ROOTFS="$1"; LABSRC="$2"; VM="$3"; shift 3
P="$(cd "$(dirname "$0")" && pwd)"
KDIR="$HOME/datasets/kernels/arm_virt"
mkdir -p "$VM/lab"
cp "$LABSRC"/launch "$LABSRC"/svcstandin "$LABSRC"/mtdshim.so "$LABSRC"/*.ko "$VM/lab/"
cp "$P/guest_poc.sh" "$VM/lab/poc.sh"
args=""
for c in "$@"; do
    name="${c%%=*}"; rest="${c#*=}"; img="${rest%%:*}"; wait_s="${rest#*:}"
    [ "$wait_s" = "$rest" ] && wait_s=100
    cp "$img" "$VM/lab/"
    args="$args $name=/lab/$(basename "$img"):$wait_s"
    # expected partition digests: ubi.mtd=4 in the command line -> rootfs goes to /dev/mtd5
    python3 -I - "$img" "$VM/lab/expected_$name.txt" <<'EOF'
import hashlib, struct, sys
img = open(sys.argv[1], 'rb').read()
h = img[:0x78]
off, secs = 0x78, []
for i in range(4):
    secs.append((off, struct.unpack_from('<I', h, 0x38 + 0x14 * i)[0]))
    off += secs[-1][1]
with open(sys.argv[2], 'w') as f:
    for part, (o, s) in (('mtd0', secs[0]), ('mtd1', secs[1]), ('mtd3', secs[2]), ('mtd4', secs[3]), ('mtd5', secs[3])):
        f.write('%s %s\n' % (part, hashlib.md5(img[o:o + s]).hexdigest()))
    # the image sections as separate files: the guest compares the flashed bytes with cmp
    for part, (o, s) in (('mtd0', secs[0]), ('mtd1', secs[1]), ('mtd3', secs[2]), ('mtd5', secs[3])):
        open(sys.argv[2].replace('expected_', 'sec_').replace('.txt', '_' + part + '.bin'), 'wb').write(img[o:o + s])
EOF
    sha256sum "$img" | awk '{print $1}' > "$VM/lab/sha256_$name.txt"
done
cat > "$VM/lab/boot" <<'EOF'
#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
for m in virtio_mmio failover net_failover virtio_net; do insmod "/lab/$m.ko" 2>/dev/null; done
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ulimit -c 0
# kernel command-line leftovers (e.g. "ubi.mtd=4") are passed to init as arguments too:
# forward only the "name=/lab/<image>" case list.
pocargs=""
for a in "$@"; do case "$a" in *=/lab/*) pocargs="$pocargs $a" ;; esac; done
echo "=== boot args ($#): $* ==="
POC_STOP_CONSUMERS="${POC_STOP_CONSUMERS:-0}" /bin/sh /lab/poc.sh $pocargs &
echo '=== exec /sbin/init ==='
exec /sbin/init
EOF
chmod +x "$VM/lab/boot"
sed -i "s|^POC_STOP_CONSUMERS=\"[^\"]*\"|POC_STOP_CONSUMERS=${POC_STOP_CONSUMERS:-0}|" "$VM/lab/boot"
grep -q "POC_STOP_CONSUMERS=${POC_STOP_CONSUMERS:-0} /bin/sh /lab/poc.sh" "$VM/lab/boot" || { echo "boot script patch failed" >&2; exit 1; }
python3 -I "$P/mkinitramfs.py" "$ROOTFS" "$VM/lab" | gzip -1 > "$VM/initramfs.cpio.gz"
ls -la "$VM/initramfs.cpio.gz" | awk '{print "[*] initramfs: " $5 " bytes (gzip)"}'

: > "$VM/console.log"
cmd=(qemu-system-arm -name B05-15-poc -M virt,highmem=off -cpu cortex-a15 -accel tcg -m 768 -smp 1
     -display none -monitor none -audio none -no-reboot
     -kernel "$KDIR/vmlinuz-6.1.0-50-armmp" -initrd "$VM/initramfs.cpio.gz"
     -append "console=ttyAMA0,115200 rdinit=/lab/boot loglevel=4 panic=-1 ubi.mtd=4 --$args"
     -netdev "user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2" -device virtio-net-device,netdev=n0
     -serial "file:$VM/console.log")
printf ' %q' "${cmd[@]}" > "$VM/qemu-command.txt"; echo >> "$VM/qemu-command.txt"
echo "[*] $(date -Is) starting VM"
"${cmd[@]}" > "$VM/qemu.err" 2>&1 &
qpid=$!
echo "$qpid" > "$VM/qemu.pid"
i=0
while kill -0 "$qpid" 2>/dev/null && [ "$i" -lt "${VM_TIMEOUT:-480}" ]; do
    if grep -aq '=== PoC done ===' "$VM/console.log" 2>/dev/null; then break; fi
    sleep 2; i=$((i + 2))
done
sleep 2
if kill -0 "$qpid" 2>/dev/null; then kill "$qpid" 2>/dev/null; sleep 3; fi
if kill -0 "$qpid" 2>/dev/null; then kill -9 "$qpid" 2>/dev/null; sleep 1; fi
wait "$qpid" 2>/dev/null
echo "[*] $(date -Is) VM stopped after ${i}s"
tr -d '\r' < "$VM/console.log" > "$VM/console.txt"
awk '/=== PoC: guest state ===/ {p=1} p' "$VM/console.txt" > "$VM/poc_console.txt"
grep -v 'Wait for ready' "$VM/poc_console.txt"
