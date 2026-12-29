#!/usr/bin/env python3
"""Build the QEMU lab artifacts for the vendor rootfs of QTECH QSR-2200-10TBX-AC 1.2.2 (B14-23).

The vendor ARM64 kernel (Baikal BM1000 / DW-UART) produces no serial output on `virt`, so the
unmodified vendor initramfs (root.cpio, used byte-for-byte) is booted with the Debian arm64
kernel `6.1.0-50-arm64`. A second, appended initramfs layer adds kernel modules and two lab-only
shell scripts. No vendor executable is modified.

Lab-only pieces (all documented in the report):
  /sbin/init  PID 1 for the guest: performs the actions of the vendor /etc/inittab, but as a plain
              shell it ignores the reboot signal that qdman sends to PID 1 about one minute after
              start on the emulated board (no reset-button GPIO, qdipc crashed, empty /boot).
  /lab.sh     loads the modules, prepares the blank SD card exactly as the factory first boot would
              (serial/MAC), fakes only /sys/kernel/baikal-smc-hw-rev/hw_rev, then prints state.
  /storage    gets the forged packages under poc/ (ext3 image filled with debugfs on the host).

usage: python3 -I build_lab.py <unpack_dir> <dl_dir> <forge_dir> <emu_dir>
  unpack_dir : root.cpio, rootfs/          (from unpack.py)
  dl_dir     : linux, kernel.deb           (Debian netboot kernel, linux-image-6.1.0-50-arm64-unsigned)
  forge_dir  : evil_*.bin                  (from make_forged_image.py)
  emu_dir    : output: linux, boot.cpio, sd.raw, forge/, layer/, build_report.txt
"""
import hashlib
import io
import re
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

WANT = """virtio_pci virtio_net virtio_rng sdhci_pci crc32c_generic ext4 vfat nls_cp437
    nls_ascii nls_utf8 tcp_diag udp_diag unix_diag tun af_key xfrm_user xfrm_interface
    esp4 esp6 ah4 ah6 af_alg algif_hash algif_skcipher 8021q bridge vrf dummy veth
    nf_conntrack nft_nat nft_ct nfnetlink_log nf_log_syslog nft_log nft_limit nft_masq
    nft_reject nft_reject_inet nft_counter nft_fib nft_fib_inet nft_chain_nat
    nf_tables nft_compat nft_quota nft_redir nft_hash nft_numgen nft_socket
    mpls_router mpls_iptunnel ip_tunnel ip_gre ipip ip6_tunnel vxlan
    ppp_generic pppoe ppp_async ppp_mppe pppox l2tp_ppp nfnetlink_queue""".split()

LAB_INIT = r"""#!/bin/sh
# Lab-only PID 1 for the QEMU run of B14-23. Same actions as the vendor /etc/inittab, but being a
# plain shell it ignores the reboot signal that the vendor qdman sends to PID 1 on the emulated
# board (see build_lab.py). /qtech/qdman itself is the untouched vendor binary, respawned on the
# console exactly as `::respawn:/qtech/qdman` would do.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
trap '' HUP INT TERM USR1 USR2
/bin/mount -t proc proc /proc
/bin/mkdir -p /dev/pts /dev/shm
/bin/mount -t devpts devpts /dev/pts
/bin/mount -t tmpfs -o nosuid,nodev,noexec tmpfs /dev/shm
/bin/mount -t tmpfs tmpfs /tmp
/bin/mount -t sysfs sysfs /sys
/bin/mkdir -p /var/log /var/tmp /var/run /var/run/dropbear
/bin/sh /lab.sh
/bin/mount -a -t vfat,ext3
/bin/mount -t cgroup2 none /sys/fs/cgroup
echo "+cpu" > /sys/fs/cgroup/cgroup.subtree_control
echo "=== LAB PID1: starting vendor /qtech/start.sh ===" > /dev/console
/bin/sh /qtech/start.sh
touch /tmp/lab-sysinit-complete
echo "=== LAB PID1: start.sh returned, respawning /qtech/qdman on the console ===" > /dev/console
while :; do
    /qtech/qdman
    echo "=== LAB PID1: qdman exited with status $? at uptime $(cut -d' ' -f1 /proc/uptime) s ===" > /dev/console
    sleep 2
done
"""

GUEST_SH = r"""#!/bin/sh
# Lab-only preparation, run by the lab PID 1 before the vendor start.sh.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "=== LAB PREP ==="
uname -a
sh /load-modules
sleep 1
cat /proc/partitions
if [ -b /dev/mmcblk0p3 ] && [ "$(cat /sys/block/mmcblk0/size)" = 1048576 ]; then
    mkdosfs -F 32 /dev/mmcblk0p1
    if mount -t vfat /dev/mmcblk0p1 /boot; then
        echo 90000000000001423 | /qtech/get_serial_cfg -y
        echo 02:14:23:00:00:10 | /qtech/get_macs_cfg -y -p 02:14:23
        umount /boot
    fi
fi
mkdir -p /var/log/frr
touch /var/log/frr/frr.log
chown frr:frr /var/log/frr /var/log/frr/frr.log
# Synthetic board revision (the Debian kernel has no baikal-smc driver), so that the vendor
# start.sh picks its packaged default configuration by itself.
if [ ! -r /sys/kernel/baikal-smc-hw-rev/hw_rev ]; then
    mkdir -p /tmp/lab-kernel /tmp/lab-kernel-view/baikal-smc-hw-rev
    if mount -o bind /sys/kernel /tmp/lab-kernel; then
        for path in /tmp/lab-kernel/*; do ln -s "$path" /tmp/lab-kernel-view/; done
        echo 1.0 > /tmp/lab-kernel-view/baikal-smc-hw-rev/hw_rev
        mount -o bind /tmp/lab-kernel-view /sys/kernel
        echo "LAB synthetic revision $(cat /sys/kernel/baikal-smc-hw-rev/hw_rev)"
    fi
fi
echo "=== LAB PREP END ==="
(
  i=0
  while [ ! -f /tmp/lab-sysinit-complete ] && [ "$i" -lt 240 ]; do sleep 2; i=$((i+1)); done
  echo "=== LAB START.SH RETURNED after $((i*2)) s ==="
  if [ -d /sys/class/net/mgmt0 ]; then dev=mgmt0; else dev=eth2; fi
  ip link set "$dev" up
  ip addr add 10.0.2.15/24 dev "$dev"
  ls -l /storage/poc /boot
  for f in /var/log/qdman_init.log /var/log/init.log; do
      if [ -f "$f" ]; then echo "--- $f"; tail -n 20 "$f"; tail -f "$f" & fi
  done
  n=0
  while [ "$n" -lt 80 ]; do
    sleep 30
    n=$((n+1))
    echo "=== LAB STATE $n (uptime $(cut -d' ' -f1 /proc/uptime) s) ==="
    ss -lntup 2>/dev/null | grep -vE '127.0.0.1:26[0-9][0-9]|\[::1\]:26'
    for p in $(pidof qdman); do
        echo "qdman pid $p: $(grep -E '^(State|Threads):' /proc/$p/status | tr '\n' ' ') wchan=$(cat /proc/$p/wchan)"
    done
    ls -lL /boot /storage/poc
    for f in /boot/boot_images_meta /boot/startup.nsh; do
        if [ -f "$f" ]; then echo "--- $f"; cat "$f"; fi
    done
    md5sum /boot/primary.img /boot/hw.dtb 2>/dev/null
    ps | grep -E 'qdman|spiflash' | grep -v grep
    echo "=== LAB STATE END $n ==="
  done
) </dev/null >/dev/console 2>&1 &
exit 0
"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def deb_members(path):
    with open(path, 'rb') as f:
        assert f.read(8) == b'!<arch>\n'
        while True:
            h = f.read(60)
            if len(h) < 60:
                break
            name = h[0:16].decode().strip().rstrip('/')
            size = int(h[48:58].decode().strip())
            data = f.read(size)
            if size % 2:
                f.read(1)
            yield name, data


def norm(s):
    return s.replace('-', '_')


def add_module_tree(deb, layer):
    blob = dict(deb_members(deb))['data.tar.xz']
    tf = tarfile.open(fileobj=io.BytesIO(blob), mode='r:xz')
    ver = None
    for t in tf:
        m = re.match(r'\./(?:usr/)?lib/modules/([^/]+)/', t.name)
        if m:
            ver = m.group(1)
            break
    moddir = layer / 'lib/modules' / ver
    moddir.mkdir(parents=True, exist_ok=True)
    ko = {norm(Path(t.name).stem): t for t in tf if t.name.endswith('.ko')}
    deps = {}

    def add(name):
        name = norm(name)
        if name in deps or name not in ko:
            return
        data = tf.extractfile(ko[name]).read()
        req = re.search(rb'\x00depends=([^\x00]*)\x00', data)[1].decode().strip()
        names = [norm(x) for x in req.split(',') if x]
        for d in names:
            add(d)
        (moddir / (name + '.ko')).write_bytes(data)
        deps[name] = names

    for item in WANT:
        add(item)
    (moddir / 'modules.dep').write_text(''.join(
        k + '.ko: ' + ' '.join(d + '.ko' for d in v) + '\n' for k, v in deps.items()))
    return ver, deps


def newc(entries):
    """entries: list of (name, mode, data, nlink) -> newc cpio bytes."""
    out = io.BytesIO()
    for i, (name, mode, data, nlink) in enumerate(entries):
        nb = name.encode() + b'\0'
        fields = [i + 100, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(nb), 0]
        out.write(b'070701' + b''.join(b'%08X' % x for x in fields) + nb)
        out.write(b'\0' * (-out.tell() % 4))
        out.write(data)
        out.write(b'\0' * (-out.tell() % 4))
    out.write(b'070701' + b'0' * 104 + b'%08X' % 11 + b'0' * 8 + b'TRAILER!!!\0')
    out.write(b'\0' * (-out.tell() % 4))
    return out.getvalue()


def main():
    U, D, F, E = (Path(x) for x in sys.argv[1:5])
    E.mkdir(parents=True, exist_ok=True)
    report = []

    def say(*a):
        line = ' '.join(str(x) for x in a)
        print(line)
        report.append(line)

    say('linux sha256', sha256(D / 'linux'), 'kernel.deb sha256', sha256(D / 'kernel.deb'))
    layer = E / 'layer'
    if layer.exists():
        subprocess.run(['rm', '-rf', '--', str(layer)], check=True)
    layer.mkdir()
    ver, deps = add_module_tree(D / 'kernel.deb', layer)
    say('modules for kernel', ver, ':', len(deps))
    (layer / 'load-modules').write_text(''.join(
        'insmod /lib/modules/%s/%s.ko || echo "LAB insmod failed: %s"\n' % (ver, n, n) for n in deps))
    (layer / 'sbin').mkdir()
    (layer / 'sbin/init').write_text(LAB_INIT)
    (layer / 'lab.sh').write_text(GUEST_SH)

    shutil_copy = subprocess.run(['cp', str(D / 'linux'), str(E / 'linux')], check=True)
    with (E / 'boot.cpio').open('wb') as dest, (U / 'root.cpio').open('rb') as src:
        len_vendor = 0
        while True:
            chunk = src.read(1 << 22)
            if not chunk:
                break
            dest.write(chunk)
            len_vendor += len(chunk)
        entries = []
        paths = sorted(layer.rglob('*'), key=lambda p: (len(p.relative_to(layer).parts), str(p)))
        for p in paths:
            rel = str(p.relative_to(layer))
            if p.is_dir():
                entries.append((rel, 0o040755, b'', 2))
            elif p.is_file():
                entries.append((rel, 0o100755 if rel in ('lab.sh', 'load-modules', 'sbin/init') else 0o100644,
                                p.read_bytes(), 1))
        dest.write(newc(entries))
        dest.flush()
        say('boot.cpio: vendor root.cpio %d bytes + lab layer %d entries (%s), total %d bytes' % (
            len_vendor, len(entries), ', '.join(e[0] for e in entries if not e[0].startswith('lib/')),
            dest.tell()))
    with (E / 'boot.cpio').open('rb') as f:
        f.seek(len_vendor)
        assert f.read(6) == b'070701'
    say('boot.cpio sha256', sha256(E / 'boot.cpio'))

    # disposable SD card: p1 FAT32 127 MiB (/boot, formatted by the guest on "first boot"),
    # p2 ext3 128 MiB (/recovery, empty), p3 ext3 256 MiB (/storage) holding the forged packages.
    mbr = bytearray(512)
    for i, (kind, base, size) in enumerate([(12, 1, 127), (131, 128, 128), (131, 256, 256)]):
        struct.pack_into('<B3sB3sII', mbr, 446 + i * 16, 0, b'\xfe\xff\xff', kind, b'\xfe\xff\xff',
                         2048 * base, 2048 * size)
    mbr[510:] = b'\x55\xaa'
    forge = E / 'forge'
    forge.mkdir(exist_ok=True)
    pkgs = sorted(F.glob('*.bin'))
    for p in pkgs:
        subprocess.run(['cp', str(p), str(forge / p.name)], check=True)
    for base, size in ((128, 128), (256, 256)):
        part = E / ('part%d.img' % base)
        with part.open('wb') as f:
            f.truncate(size * 1048576)
        subprocess.run(['mkfs.ext3', '-F', '-q', '-b', '4096', '-E', 'nodiscard,lazy_itable_init=1,'
                        'lazy_journal_init=1', str(part), str(size * 256)], check=True)
        if base == 256:
            subprocess.run(['debugfs', '-w', '-R', 'mkdir /poc', str(part)], check=True,
                           stdout=subprocess.DEVNULL)
            for p in pkgs:
                subprocess.run(['debugfs', '-w', '-R', 'write %s poc/%s' % (p.resolve(), p.name), str(part)],
                               check=True, stdout=subprocess.DEVNULL)
        with (E / 'sd.raw').open('w+b' if base == 128 else 'r+b') as disk:
            disk.truncate(512 * 1024 ** 2)
            disk.seek(0)
            disk.write(mbr)
            disk.seek(base * 1048576)
            with part.open('rb') as f:
                shutil_copy = f.read(1 << 22)
                while shutil_copy:
                    disk.write(shutil_copy)
                    shutil_copy = f.read(1 << 22)
        part.unlink()
    say('sd.raw 512 MiB: p1 FAT32 127 MiB, p2 ext3 128 MiB, p3 ext3 256 MiB with /poc/%s' %
        ', '.join(p.name for p in pkgs))
    subprocess.run(['debugfs', '-R', 'ls -l /poc', str(E / 'sd.raw') + '?offset=%d' % (256 * 1048576)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (E / 'build_report.txt').write_text('\n'.join(report) + '\n')


if __name__ == '__main__':
    main()
