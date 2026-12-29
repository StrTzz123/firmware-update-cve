#!/usr/bin/env python3
"""B08-07 full-system run: boot the vendor userland (BusyBox init, inittab, rcS, /home/hik/start.sh) on
qemu-system-arm virt with the Debian armmp kernel, then run the entry-patched vendor hicore *inside the
guest* (native ARM) on the original / forged images.  No network device is attached.

Usage: fs_run.py <rootfs/fs> <l2 dir> <out dir>
Writes <out dir>/virt.cpio, console.log, qemu.log, run.log.
"""
import datetime, os, stat, subprocess as sp, sys, time
from pathlib import Path

KERNEL = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
IMAGES = ('orig.dav', 'forged.dav', 'tampered_stale_sum.dav')
PAYLOAD_OFF = 10112394      # start.sh offset inside every test image (ends at 10113354)
PAYLOAD_LEN = 960

TEST_SH = r'''#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec >/dev/console 2>&1
sleep 40
echo '[lab] === in-guest verification begin ==='
echo "[lab] $(cat /proc/version)"
ls -l /home/hik/start.sh
for img in orig forged tampered_stale_sum; do
  echo "[lab] --- header check only: /lab/hicore_stub /lab/images/$img.dav"
  /lab/hicore_stub /lab/images/$img.dav
  echo "[lab] exit=$?"
  echo "[lab] --- header check + per-file write of start.sh (table index 9): /lab/hicore_stub /lab/images/$img.dav 9"
  /lab/hicore_stub /lab/images/$img.dav 9
  echo "[lab] exit=$?"
  ls -l /home/hik/start.sh
  echo "[lab] lines mentioning busybox in the written /home/hik/start.sh:"
  sed -n '/busybox/p' /home/hik/start.sh
  dd if=/lab/images/$img.dav of=/tmp/payload.sh bs=1 skip=%d count=%d 2>/dev/null
  if [ "$(cat /tmp/payload.sh)" = "$(cat /home/hik/start.sh)" ]; then echo "[lab] written /home/hik/start.sh == start.sh payload of $img.dav"; else echo "[lab] written /home/hik/start.sh DIFFERS from the start.sh payload of $img.dav"; fi
done
echo '[lab] === in-guest verification end ==='
''' % (PAYLOAD_OFF, PAYLOAD_LEN)

INIT_SH = r'''#!/bin/sh
export HOME=/ PATH=/bin:/sbin:/home/hik:/home/app:/opt/dvrCmd
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
/bin/sh /lab/test &
exec /bin/init
'''


def build(root, l2, out):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from forge import backdoor
    assert backdoor((l2 / 'images/orig.dav').read_bytes()[PAYLOAD_OFF:PAYLOAD_OFF + PAYLOAD_LEN]) == \
        (l2 / 'images/forged.dav').read_bytes()[PAYLOAD_OFF:PAYLOAD_OFF + PAYLOAD_LEN], 'payload offset mismatch'
    buf = bytearray()
    ino = 0

    def record(path, mode, data=b'', dev=(0, 0)):
        nonlocal ino
        ino += 1
        name = os.fsencode(path) + b'\0'
        fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, dev[0], dev[1], len(name), 0]
        hdr = b'070701' + b''.join(('%08x' % v).encode() for v in fields) + name
        buf.extend(hdr + b'\0' * (-len(hdr) % 4))
        buf.extend(data + b'\0' * (-len(data) % 4))

    def add(p, rel):
        st = p.lstat()
        if stat.S_ISDIR(st.st_mode):
            record(rel, stat.S_IFDIR | 0o755)
            for q in sorted(p.iterdir()):
                add(q, rel + '/' + q.name)
        elif stat.S_ISLNK(st.st_mode):
            record(rel, stat.S_IFLNK | 0o777, os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(st.st_mode):
            record(rel, stat.S_IFREG | (st.st_mode & 0o755), p.read_bytes())
        else:
            raise ValueError(rel)

    for p in sorted(root.iterdir()):
        add(p, p.name)
    for name, major, minor in (('console', 5, 1), ('null', 1, 3), ('ttyS0', 4, 64)):
        record('dev/' + name, stat.S_IFCHR | 0o666, dev=(major, minor))
    record('lab', stat.S_IFDIR | 0o755)          # directory records first: the kernel does not create parents
    record('lab/hicore_stub', stat.S_IFREG | 0o755, (l2 / 'hicore_stub').read_bytes())
    record('lab', stat.S_IFDIR | 0o755)
    record('lab/init', stat.S_IFREG | 0o755, INIT_SH.encode())
    record('lab/test', stat.S_IFREG | 0o755, TEST_SH.encode())
    record('lab/images', stat.S_IFDIR | 0o755)
    for i in IMAGES:
        record('lab/images/' + i, stat.S_IFREG | 0o644, (l2 / 'images' / i).read_bytes())
    record('TRAILER!!!', 0)
    buf.extend(bytes(-len(buf) % 512))
    (out / 'virt.cpio').write_bytes(buf)
    print('initramfs %d bytes, %d inodes' % (len(buf), ino))


def run(out):
    cmd = ['qemu-system-arm', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '1024M', '-smp', '1', '-accel', 'tcg',
           '-nodefaults', '-display', 'none', '-no-reboot', '-monitor', 'none', '-serial', 'stdio',
           '-kernel', str(KERNEL), '-initrd', str(out / 'virt.cpio'),
           '-append', 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs panic=-1',
           '-pidfile', str(out / 'virt.pid')]
    log = (out / 'run.log').open('w')

    def now():
        return datetime.datetime.now().astimezone().isoformat(timespec='seconds')

    def say(*a):
        log.write(now() + ' ' + ' '.join(map(str, a)) + '\n')
        log.flush()

    say(' '.join(cmd))
    cons = out / 'console.log'
    with cons.open('wb') as serial, (out / 'qemu.log').open('wb') as err:
        vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=serial, stderr=err)
        try:
            say('pid', vm.pid)
            start = time.monotonic()
            while vm.poll() is None and time.monotonic() - start < 150:
                time.sleep(1)
                data = cons.read_bytes()
                if b'in-guest verification end' in data:
                    break
                if b'Kernel panic' in data:
                    say('kernel panic')
                    break
        finally:
            if vm.poll() is None:
                say('stop', vm.pid)
                vm.terminate()
                try:
                    vm.wait(timeout=7)
                except sp.TimeoutExpired:
                    vm.kill(); vm.wait()
            say('qemu exit', vm.returncode)
    log.close()
    left = sp.run(['pgrep', '-a', 'qemu-system'], stdout=sp.PIPE).stdout.decode()
    mine = [l for l in left.splitlines() if str(out) in l]
    say_left = 'leftover VMs using this work dir: %d' % len(mine)
    with (out / 'run.log').open('a') as f:
        f.write(now() + ' ' + say_left + '\n')
    print(say_left)


if __name__ == '__main__':
    if sys.argv[1] == 'build':
        build(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        run(Path(sys.argv[2]))
