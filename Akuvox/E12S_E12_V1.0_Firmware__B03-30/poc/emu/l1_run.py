#!/usr/bin/env python3
"""B03-30 Level-1 driver: boot the vendor userland full-system (QEMU Malta, Debian 4.19 kernel) and run
the UNMODIFIED vendor updater on a test image inside the guest. One VM at a time.

  ROOTFS=<rootfs dir> l1_run.py <out_root> <app_tree> <runner: test|bootcheck> <rom files...>

Writes <out_root>/<LAB_TAG>/{lab.log,console.log,result.json,qemu-argv.txt,build.txt}; the built initramfs
is kept in <out_root>/<LAB_TAG>/initramfs.build/ (delete it yourself).
"""
import os, sys, subprocess as sp, time, hashlib, json, shlex, datetime
from pathlib import Path

W = Path(__file__).resolve().parent
ROOTFS = Path(os.environ['ROOTFS'])          # squashfs #4 extraction
KERNEL = Path.home() / 'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
MODS = Path(os.environ.get('MODS', Path.home() / 'datasets/kernels/malta_419_modules'))
args = sys.argv[1:]
upg = '/app/bin/upgradetool'
for a in list(args):
    if a.startswith('--upgrader='):
        upg = a.split('=', 1)[1]; args.remove(a)
out_root, app_tree, runner, roms = Path(args[0]), str(Path(args[1]).resolve()), args[2], [os.path.abspath(x) for x in args[3:]]
tag = os.environ.get('LAB_TAG') or datetime.datetime.now(datetime.timezone.utc).strftime('run-%H%M%S')
out = out_root / tag
out.mkdir(parents=True, exist_ok=True)
guest = out_root / tag / 'initramfs.build'
guest.mkdir(parents=True, exist_ok=True)
start = (W / 'lab' / 'start').read_text().replace('/lab/test "$TEST"', '/lab/%s "$TEST"' % runner).replace('$TEST', ('/lab/' + os.path.basename(roms[0])) if roms else 'none')
(guest / 'start').write_text(start)
cpio = guest / 'guest.cpio'
r = sp.run([os.environ.get('PY', sys.executable), '-I', str(W / 'l1_build.py'), str(ROOTFS), app_tree, str(cpio), str(W / 'lab'), str(MODS)] + roms, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, env=dict(os.environ, LAB_START=str(guest / 'start')))
(out / 'build.txt').write_text('app tree: %s\nrunner: %s\nroms: %s\n%s' % (app_tree, runner, roms, r.stdout))
print(r.stdout.strip())
if r.returncode:
    sys.exit('build failed')
argv = ['/usr/bin/qemu-system-mipsel', '-name', 'B03-30-lab-' + tag, '-M', 'malta', '-cpu', '24Kf', '-m', '384', '-nodefaults', '-no-reboot', '-display', 'none', '-monitor', 'none',
        '-serial', 'file:' + str(out / 'console.log'), '-serial', 'file:' + str(out / 'lab.log'),
        '-kernel', str(KERNEL), '-initrd', str(cpio),
        '-append', 'console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=-1 loglevel=7',
        '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24', '-device', 'pcnet,netdev=lan,mac=52:54:00:03:30:01', '-pidfile', str(guest / 'qemu.pid')]
(out / 'qemu-argv.txt').write_text(shlex.join(argv) + '\n')
meta = {'tag': tag, 'runner': runner, 'app_tree': str(app_tree), 'upgrader': upg, 'roms': {os.path.basename(p): hashlib.sha256(open(p, 'rb').read()).hexdigest() for p in roms},
        'started': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'limit_s': 150}
t0 = time.monotonic()
with open(out / 'qemu.stderr', 'wb') as err:
    p = sp.Popen(argv, stdin=sp.DEVNULL, stdout=err, stderr=err)
    stopped = False
    try:
        while p.poll() is None and time.monotonic() - t0 < meta['limit_s']:
            time.sleep(1)
    finally:
        if p.poll() is None:
            stopped = True
            p.terminate()
            try: p.wait(timeout=8)
            except sp.TimeoutExpired: p.kill(); p.wait()
        meta['qemu_exit'] = p.returncode
        meta['seconds'] = round(time.monotonic() - t0, 1)
        meta['stopped_by_driver'] = stopped
        (out / 'result.json').write_text(json.dumps(meta, indent=2) + '\n')
print(json.dumps(meta))
