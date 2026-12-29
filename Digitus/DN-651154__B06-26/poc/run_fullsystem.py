#!/usr/bin/env python3
"""B06-26 Digitus DN-651154 V3.0.6.1 - Level 1 (full-system) PoC run.

Boots the unmodified vendor initramfs (BusyBox, uClibc, /runos/bin/runos_upgrade) on
qemu-system-mips (Malta, 24Kf, Debian 4.19 kernel) and runs the vendor flasher natively on
the update images.  guest-poc-init.sh is appended to the archive as /lab/init and becomes
PID 1 (rdinit=/lab/init); the images are appended as /lab/img/<n>-<name> and run in argv order.

usage: python3 -I run_fullsystem.py <initramfs.cpio> <out_dir> <image.trx> [<image.trx> ...] [-- <kernel>]
  <initramfs.cpio>  the newc archive extracted from the vendor .trx by unpack.py
The serial console is saved to <out_dir>/fullsystem_serial.log.

Only one QEMU process is started; it is always terminated in a finally block.
"""
import gzip, shlex, stat, subprocess, sys, time
from pathlib import Path

args = sys.argv[1:]
kernel = Path.home() / 'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
if '--' in args:
    i = args.index('--'); kernel = Path(args[i + 1]); args = args[:i]
cpio, out, images = Path(args[0]), Path(args[1]), [Path(a) for a in args[2:]]
here = Path(__file__).resolve().parent
out.mkdir(parents=True, exist_ok=True)

# ---- append our files to the vendor archive (second concatenated newc stream) --------
extra = bytearray()
def append(name, mode, data=b'', dev=(0, 0)):
    nb = name.encode() + b'\0'
    fields = [append.ino, mode, 0, 0, 1, 0, len(data), 0, 0, *dev, len(nb), 0]
    append.ino += 1
    extra.extend(b'070701' + b''.join(b'%08x' % n for n in fields) + nb)
    extra.extend(bytes(-len(extra) % 4)); extra.extend(data); extra.extend(bytes(-len(extra) % 4))
append.ino = 50000
append('dev/console', stat.S_IFCHR | 0o600, dev=(5, 1))
append('lab', stat.S_IFDIR | 0o755)
append('lab/init', stat.S_IFREG | 0o755, (here / 'guest-poc-init.sh').read_bytes())
append('lab/proc_mtd', stat.S_IFREG | 0o644, b'dev:    size   erasesize  name\nmtd6: 01000000 00040000 "Image"\n')
append('lab/img', stat.S_IFDIR | 0o755)
for n, im in enumerate(images, 1):        # numeric prefix = run order in the guest
    append('lab/img/%d-%s' % (n, im.name), stat.S_IFREG | 0o644, im.read_bytes())
append('TRAILER!!!', 0)
(out / 'vm.cpio.gz').write_bytes(gzip.compress(cpio.read_bytes() + extra, compresslevel=2, mtime=0))

cmd = ['qemu-system-mips', '-name', 'B06-26-poc', '-no-user-config', '-M', 'malta', '-cpu', '24Kf', '-m', '256',
       '-accel', 'tcg', '-kernel', str(kernel), '-initrd', str(out / 'vm.cpio.gz'),
       '-append', 'console=ttyS0,115200 rdinit=/lab/init panic=-1 quiet loglevel=3',
       '-display', 'none', '-monitor', 'none', '-serial', 'file:' + str(out / 'fullsystem_serial.log'),
       '-nic', 'none', '-no-reboot', '-pidfile', str(out / 'vm.pid')]
print('$ ' + shlex.join(cmd))
print('start ' + time.strftime('%Y-%m-%dT%H:%M:%S%z'), '| images:', ', '.join(i.name for i in images))
with (out / 'qemu.log').open('wb') as qlog:
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
    try:
        started = time.monotonic()
        while proc.poll() is None and time.monotonic() - started < 180:
            p = out / 'fullsystem_serial.log'
            if p.exists() and b'all images done' in p.read_bytes():
                time.sleep(2)          # let poweroff finish
                break
            time.sleep(0.5)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
print('qemu exit status %d after %d s' % (proc.returncode, time.monotonic() - started))

text = (out / 'fullsystem_serial.log').read_bytes().replace(b'\r', b'').decode('latin1')
a = text.find('B06-26 |'); b = text.find('all images done')
for name in ('vm.cpio.gz', 'vm.pid'):          # keep the text evidence only
    (out / name).unlink(missing_ok=True)
print('--- serial console (vendor initramfs boot, PoC part) ---')
print(text[a:b + len('all images done')] if a >= 0 and b >= 0 else text[-4000:])
print('--- end ---')
