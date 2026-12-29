"""Run ONE QEMU VM for the B15-24 PoC and always reap it (no background process left)."""
import json, os, shlex, signal, subprocess as sp, sys, time
from pathlib import Path
w = Path(sys.argv[1]); tag = sys.argv[2]; limit = int(sys.argv[3])
d = w / 'emu' / tag; d.mkdir(exist_ok=True)
kernel = Path.home() / 'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
args = ['qemu-system-mipsel', '-name', 'B15-24-poc', '-M', 'malta', '-cpu', '24Kf', '-accel', 'tcg', '-m', '256',
        '-display', 'none', '-monitor', 'none', '-no-reboot',
        '-kernel', str(kernel), '-initrd', str(w / 'emu/poc.cpio.gz'),
        '-append', 'console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=0 loglevel=7',
        '-serial', 'file:' + str(d / 'console.log'), '-serial', 'file:' + str(d / 'poc.log'),
        '-nic', 'user,model=pcnet,restrict=off,net=10.0.2.0/24',
        '-pidfile', str(w / 'emu/vm.pid')]
(d / 'qemu.cmd').write_text(shlex.join(args) + '\n')
def stop(*a): raise KeyboardInterrupt
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM): signal.signal(s, stop)
meta = {'start': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'cmd': shlex.join(args)}
t0 = time.monotonic()
with (d / 'qemu.stderr.log').open('wb') as err:
    vm = sp.Popen(args, stdin=sp.DEVNULL, stdout=err, stderr=err)
    try:
        while vm.poll() is None and time.monotonic() - t0 < limit:
            time.sleep(2)
            if (d / 'poc.log').exists() and b'[LAB] chain finished' in (d / 'poc.log').read_bytes():
                time.sleep(5); break
            if (d / 'console.log').exists() and b'Kernel panic - not syncing' in (d / 'console.log').read_bytes()[-16384:]:
                meta['stop'] = 'kernel panic'; time.sleep(3); break
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=15)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
meta.update(end=time.strftime('%Y-%m-%dT%H:%M:%S%z'), seconds=round(time.monotonic() - t0, 1), qemu_exit=vm.returncode)
(d / 'run.json').write_text(json.dumps(meta, indent=2) + '\n')
print(json.dumps(meta, indent=2))
