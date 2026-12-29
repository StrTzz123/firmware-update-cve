#!/usr/bin/env python3
"""B09-24 - boot the initramfs of an original / forged `nos.img` in full-system QEMU and capture the console.

The vendor kernel (Linux 2.6.21, Broadcom BCM5836 board support) cannot start on the Malta
machine QEMU offers, so - like the earlier boot record in emulation_evidence/ - the stock
Debian `vmlinux-4.19.0-21-4kc-malta` kernel boots the image's own initramfs (rdinit=/init,
BusyBox init -> /etc/inittab -> /etc/init.sh).  A small extra cpio appended after the image's
initramfs only adds an observer script (/lab/watch.sh) that prints, after the vendor init.sh,
whether the injected command ran.  One VM at a time; it is terminated when the observer is done.

usage: fs_boot.py <nos.img> <label> <outdir>
"""
import sys, os, io, gzip, lzma, struct, subprocess, time, shlex, datetime

def newc(name, data, mode):
    name = name.encode() + b'\0'
    fields = [0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0]
    hdr = b'070701' + b''.join(b'%08X' % f for f in fields) + name
    rec = hdr + b'\0' * (-len(hdr) & 3) + data + b'\0' * (-len(data) & 3)
    return rec

WATCH = r'''#!/bin/sh
echo "=== WATCH START ==="
echo "--- marker file written by the command injected into /etc/init.sh:"
ls -l /tmp/b09-24-poc 2>&1
cat /tmp/b09-24-poc 2>&1
echo "--- lines mentioning the B09-24 payload in /etc/init.sh:"
grep -n 'B09-24' /etc/init.sh; echo "(grep exit $?)"
echo "--- how /etc/profile hands over the console:"
grep -n 'nos_console\|^/bin/sh\|[[:space:]]/bin/sh' /etc/profile
echo "--- user processes:"
ps | grep -v '\['
echo "=== WATCH DONE ==="
'''
INITTAB = '::sysinit:/etc/init.sh\n::sysinit:/lab/watch.sh\ntty1::respawn:-/bin/sh\n::restart:/sbin/init\n'

def main():
    src, label, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    img = open(src, 'rb').read()
    size = struct.unpack('>I', img[0x10c:0x110])[0]
    kernel = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[0x140:0x140 + size])
    cpio = gzip.GzipFile(fileobj=io.BytesIO(kernel[0x22b000:])).read()
    trailer = newc('TRAILER!!!', b'', 0)
    initrd = cpio + newc('etc/inittab', INITTAB.encode(), 0o100755) + newc('lab', b'', 0o040755) \
        + newc('lab/watch.sh', WATCH.encode(), 0o100755) + trailer + b'\0' * (-len(trailer) & 511)
    rd = os.path.join(out, 'initrd-%s.cpio' % label)
    open(rd, 'wb').write(initrd)

    kernel_file = os.path.expanduser('~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta')
    console = os.path.join(out, 'console-%s.log' % label)
    name = 'B09-24-fs-' + label
    cmd = ['qemu-system-mips', '-name', name, '-M', 'malta', '-cpu', '24Kf', '-m', '256M', '-nodefaults',
           '-display', 'none', '-monitor', 'none', '-no-reboot', '-serial', 'file:' + console,
           '-pidfile', os.path.join(out, '%s.pid' % label), '-kernel', kernel_file, '-initrd', rd,
           '-append', 'console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=-1 loglevel=4', '-nic', 'none']
    def now():
        return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    def others():
        o = subprocess.run(['pgrep', '-a', 'qemu-system'], capture_output=True, text=True).stdout.splitlines()
        return [l.split()[0] for l in o if name not in l]
    def record(*a):
        line = now() + ' ' + ' '.join(str(x) for x in a)
        print(line, flush=True)
        with open(os.path.join(out, 'vm-%s.log' % label), 'a') as f:
            f.write(line + '\n')
    log = os.path.join(out, 'vm-%s.log' % label)
    if os.path.exists(log):
        os.unlink(log)
    record('exec', shlex.join(cmd))
    record('other qemu-system processes on this host (not touched)', others())
    limit, t0, status = 150, time.monotonic(), 'timeout'
    with open(os.path.join(out, 'qemu-%s.stderr' % label), 'wb') as err:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=err, stderr=subprocess.STDOUT)
        try:
            record('started pid', p.pid)
            while p.poll() is None and time.monotonic() - t0 < limit:
                time.sleep(0.5)
                if os.path.exists(console) and b'=== WATCH DONE ===' in open(console, 'rb').read():
                    status = 'observer finished'
                    time.sleep(1.5)
                    break
            if status == 'timeout' and p.poll() is None:
                record('no observer marker within', limit, 's')
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill(); p.wait()
            record('stopped, qemu exit status', p.returncode, 'elapsed %.1fs' % (time.monotonic() - t0), '-', status)
            record('qemu-system processes with this run\'s name left:', [l for l in subprocess.run(
                ['pgrep', '-a', 'qemu-system'], capture_output=True, text=True).stdout.splitlines() if name in l])
    print('console:', console)

if __name__ == '__main__':
    main()
