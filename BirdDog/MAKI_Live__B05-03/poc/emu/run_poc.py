#!/usr/bin/env python3
"""Full-system QEMU PoC for BirdDog MAKI Live 6.1.116 (B05-03).

Boots the vendor rootfs (initramfs => / plus the UBI `customer` volume => /app, staged by
unpack_rootfs.py) on qemu-system-arm -M virt with a Debian armv7 compat kernel, lets the
vendor /etc/init.d/rcS -> /app/shell/start.sh come up, then runs the UNMODIFIED vendor
/app/service/upgradeimg on (1) a package whose only change is <PreWrcmd>/<sufcmd> in
upgrade.xml and (2) the original vendor package as a control.

Usage: run_poc.py <maki.img> <poc.img> <workdir> <outdir>
  <workdir> must already contain rootfs/ from unpack_rootfs.py.
Outputs in <outdir>: qemu.cmd, console.log, transcript.txt, state.json
"""
import gzip
import os
import shlex
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

stock, poc, work, out = (Path(a) for a in sys.argv[1:5])
HERE = Path(__file__).resolve().parent
rootfs = work / 'rootfs'
assert (rootfs / 'app/service/upgradeimg').is_file(), 'run unpack_rootfs.py first'
K = Path.home() / 'datasets/kernels/arm_virt'
NAME = 'B05-03-poc'
out.mkdir(parents=True, exist_ok=True)


def stamp():
    return datetime.now(timezone.utc).isoformat()


# ---- lab overlay (later cpio entries override the vendor files of the same path) ----
extra = work / 'extra'
shutil.rmtree(extra, ignore_errors=True)
(extra / 'qemu').mkdir(parents=True)
for m in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
    shutil.copy(K / 'modules' / f'{m}.ko', extra / 'qemu')
shutil.copy(HERE / 'preinit', extra / 'preinit')
shutil.copy(HERE / 'guest_poc.sh', extra / 'qemu/poc')
(extra / 'preinit').chmod(0o755)
(extra / 'qemu/poc').chmod(0o755)
shutil.copy(stock, extra / 'qemu/stock.img')
shutil.copy(poc, extra / 'qemu/poc.img')
# rcS: the two steps that need the real NAND (srv_upgrade, guide_param) cannot run on the
# compat kernel (no UBI); everything else, including /app/shell/start.sh, is vendor code.
rcs = (rootfs / 'etc/init.d/rcS').read_text()
lab_rcs = rcs
for line in ('srv_upgrade >> /dev/ttyS0', 'guide_param >> /dev/ttyS0'):
    assert line in lab_rcs, line
    lab_rcs = lab_rcs.replace(line, f'echo "QEMU-LAB: skip {line.split()[0]} (no UBI/NAND on the compat kernel)"')
p = extra / 'etc/init.d/rcS'
p.parent.mkdir(parents=True)
p.write_text(lab_rcs)
p.chmod(0o755)
# start.sh exits at line 217 unless the parameter volume holds a MAC
(extra / 'parameter0').mkdir()
(extra / 'parameter0/MACAddress').write_text('52:54:00:05:03:01\n')


def pack_newc(tree, fp):
    ino = 1
    entries = []
    for dirpath, dirnames, filenames in os.walk(tree):
        for n in sorted(dirnames) + sorted(filenames):
            entries.append(Path(dirpath) / n)
    for path in entries:
        rel = path.relative_to(tree).as_posix()
        st = path.lstat()
        kind = stat.S_IFMT(st.st_mode)
        data = b''
        if kind == stat.S_IFREG:
            data = path.read_bytes()
        elif kind == stat.S_IFLNK:
            data = os.readlink(path).encode()
        nmode = (st.st_mode & 0o7777) | kind
        name = rel.encode() + b'\0'
        hdr = b'070701' + b''.join(f'{v:08x}'.encode() for v in (
            ino, nmode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0))
        fp.write(hdr + name + b'\0' * (-(110 + len(name)) % 4))
        fp.write(data + b'\0' * (-len(data) % 4))
        ino += 1
    name = b'TRAILER!!!\0'
    fp.write(b'070701' + b''.join(f'{v:08x}'.encode() for v in (ino, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0))
             + name + b'\0' * (-(110 + len(name)) % 4))


initrd = work / 'virt.cpio.gz'
t0 = time.monotonic()
with open(work / 'virt.cpio', 'wb') as fp:
    pack_newc(rootfs, fp)
    pack_newc(extra, fp)
with open(work / 'virt.cpio', 'rb') as fi, gzip.open(initrd, 'wb', compresslevel=1) as fo:
    shutil.copyfileobj(fi, fo)
(work / 'virt.cpio').unlink()
print(f'initramfs {initrd.stat().st_size} bytes packed in {time.monotonic() - t0:.1f}s', flush=True)

append = ('console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/preinit '
          'panic=-1 mma_heap=mma_heap_name0,miu=0,sz=0x8000000')
cmd = ['qemu-system-arm', '-name', NAME, '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-smp', '2',
       '-m', '768M', '-accel', 'tcg', '-nodefaults', '-no-user-config', '-display', 'none',
       '-monitor', 'none', '-serial', 'stdio', '-no-reboot',
       '-kernel', str(K / 'vmlinuz-6.1.0-50-armmp'), '-initrd', str(initrd), '-append', append,
       '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2',
       '-device', 'virtio-net-device,netdev=lan,mac=52:54:00:05:03:01']
(out / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')
log = out / 'console.log'
LIMIT = 420
status = {}
with log.open('wb') as serial, (out / 'qemu.stderr').open('wb') as err:
    started = time.monotonic()
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=serial, stderr=err)
    status = dict(start=stamp(), pid=proc.pid, name=NAME)
    try:
        while proc.poll() is None and time.monotonic() - started < LIMIT:
            if b'=== B05-03 POC DONE ===' in log.read_bytes():
                break
            time.sleep(1)
    finally:
        status.update(stop=stamp(), elapsed_s=round(time.monotonic() - started, 2),
                      stopped_by_runner=proc.poll() is None)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        status['returncode'] = proc.returncode
        (out / 'state.json').write_text(str(status) + '\n')
raw = log.read_bytes().replace(b'\r\n', b'\n')
text = raw.decode('latin-1')
a = text.find('=== B05-03 POC BEGIN ===')
b = text.find('=== B05-03 POC DONE ===')
body = text[a:b + len('=== B05-03 POC DONE ===')] if a >= 0 and b >= 0 else ''
(out / 'transcript.txt').write_text(body + '\n')
print(body if body else 'PoC markers not found in console.log')
print(status)
