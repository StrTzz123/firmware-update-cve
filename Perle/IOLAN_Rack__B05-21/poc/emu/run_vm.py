#!/usr/bin/env python3
"""B05-21 lab driver: boot a firmware rootfs tree on qemu-system-arm virt and probe it.

usage: run_vm.py <lab_dir> <out_dir> <kind>      kind = forged | vendor
<lab_dir> must contain rootfs_<kind>/ (tree to boot), lab-init, observe, chkimg, *.ko,
vendor_firmware.bin, forged.itb and the Debian armmp kernel is taken from ~/datasets/kernels.

The VM uses slirp with restrict=on; only 127.0.0.1:<port> -> guest 80 is forwarded.
It boots once, the guest observer prints markers on the serial console, the driver sends the
HTTP probes from the host when '=== PROBE NOW ===' appears, and the guest powers itself off.
"""
import datetime
import os
import re
import shlex
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path

lab, outd, kind = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
out = outd / kind
out.mkdir(parents=True, exist_ok=True)
rootfs = lab / ('rootfs_' + kind)
kernel = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
assert not any('B05-21' in l for l in sp.run(['pgrep', '-a', 'qemu-system'], capture_output=True, text=True).stdout.splitlines()), 'B05-21 VM already running'

# --- inittab: keep the vendor sysinit sequence, make it visible, drop the respawning perleinit
it = (rootfs / 'etc/inittab').read_text()
it2 = '\n'.join(l for l in it.splitlines() if l != 'null::respawn:/usr/bin/perleinit')
it2 = it2.replace('null::', '::')
it2 = it2.replace('::sysinit:/usr/bin/init_var', '::sysinit:/usr/bin/init_var\n::sysinit:/bin/mkdir -p /var/volatile/log /var/volatile/tmp')
it2 = it2.replace('::sysinit:/bin/mount -a', '::sysinit:/bin/mount -a\n::sysinit:/bin/mount -t tmpfs tmpfs /product') + '\n'
(out / 'inittab.lab').write_text(it2)

# --- initramfs: rootfs tree + /lab overlay (later entries win)
work = lab / ('cpio_' + kind)
work.mkdir(exist_ok=True)
extra = work / 'extra'
(extra / 'lab').mkdir(parents=True, exist_ok=True)
(extra / 'etc').mkdir(parents=True, exist_ok=True)
for ko in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
    (extra / 'lab' / (ko + '.ko')).write_bytes((lab / (ko + '.ko')).read_bytes())
(extra / 'lab' / 'observe').write_bytes((lab / 'observe').read_bytes())
(extra / 'lab' / 'chkimg').write_bytes((lab / 'chkimg').read_bytes())
(extra / 'lab' / 'vendor_firmware.bin').write_bytes((lab / 'vendor_firmware.bin').read_bytes())
(extra / 'lab' / 'forged.itb').write_bytes((lab / 'forged.itb').read_bytes())
(extra / 'lab-init').write_bytes((lab / 'lab-init').read_bytes())
(extra / 'etc' / 'inittab').write_text(it2)
for p in ('lab-init', 'lab/observe', 'lab/chkimg'):
    os.chmod(extra / p, 0o755)
cpio = os.environ.get('CPIO', 'cpio')
base = work / 'base.cpio'
if not base.exists() or os.environ.get('REBUILD') != '0':
    with base.open('wb') as f:
        sp.run('cd %s && find . ! -path ./etc/inittab -print0 | LC_ALL=C sort -z | %s --null -o -H newc --owner=0:0' % (shlex.quote(str(rootfs)), cpio), shell=True, stdout=f, check=True)
xcp = work / 'extra.cpio'
with xcp.open('wb') as f:
    sp.run('cd %s && find . \\( -type f -o -path ./lab \\) -print0 | LC_ALL=C sort -z | %s --null -o -H newc --owner=0:0' % (shlex.quote(str(extra)), cpio), shell=True, stdout=f, check=True)
boot = work / 'boot.cpio'
with boot.open('wb') as f:
    for p in (base, xcp):
        f.write(p.read_bytes())

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
console = out / 'console.log'
console.write_bytes(b'')
qemu = ['qemu-system-arm', '-name', 'B05-21-' + kind, '-no-user-config', '-nodefaults', '-M', 'virt,highmem=off',
        '-cpu', 'cortex-a15', '-m', '1024', '-accel', 'tcg', '-smp', '1', '-display', 'none', '-monitor', 'none',
        '-no-reboot', '-serial', 'file:' + str(console), '-pidfile', str(work / 'guest.pid'),
        '-kernel', str(kernel), '-initrd', str(boot),
        '-append', 'console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/lab-init panic=-1 loglevel=7',
        '-netdev', 'user,id=lab,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:%d-192.168.0.1:80' % port,
        '-device', 'virtio-net-device,netdev=lab']
log = open(out / 'run.log', 'w', buffering=1)


def record(*a):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(), *a, file=log, flush=True)
    print(*a, flush=True)


def stop(*a):
    raise SystemExit(128 + a[0])


for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(sig, stop)


def capture(cmd, name):
    record(shlex.join(cmd))
    with open(out / name, 'wb') as f:
        r = sp.run(cmd, stdout=f, stderr=sp.STDOUT)
    record(name, 'exit', r.returncode)


def http(path, name):
    capture(['curl', '-q', '--noproxy', '*', '-sS', '-i', '--max-time', '8', '-H', 'Host: 192.168.0.1',
             '-H', 'Connection: close', 'http://127.0.0.1:%d%s' % (port, path)], name)


record('initrd bytes', boot.stat().st_size)
record(shlex.join(qemu))
with open(out / 'qemu.stderr.log', 'wb') as err:
    vm = sp.Popen(qemu, stdin=sp.DEVNULL, stdout=err, stderr=err)
try:
    record('pid', vm.pid, 'host_port', port)
    start = time.monotonic()
    probed = False
    while vm.poll() is None:
        b = console.read_bytes()
        if b'=== PROBE NOW ===' in b and not probed:
            probed = True
            time.sleep(1)
            capture(['ss', '-lntp', 'sport', '=', ':' + str(port)], 'host-ss.txt')
            http('/', 'http_index.txt')
            http('/b05_21_poc.txt', 'http_poc.txt')
            http('/no_such_file_b05_21', 'http_missing.txt')
        if time.monotonic() - start > 400 or b'Kernel panic - not syncing' in b:
            record('Stopping at time/panic limit')
            break
        time.sleep(.5)
finally:
    if vm.poll() is None:
        vm.terminate()
        try:
            vm.wait(timeout=5)
        except sp.TimeoutExpired:
            vm.kill()
            vm.wait()
    record('VM exit', vm.returncode)
    record('serial bytes', len(console.read_bytes()))
