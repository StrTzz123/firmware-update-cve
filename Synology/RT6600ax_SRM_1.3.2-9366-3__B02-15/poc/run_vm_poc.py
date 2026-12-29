#!/usr/bin/env python3
"""Run the B02-15 PoC VM once (foreground; no network; loopback-free) and reap it.

usage: run_vm_poc.py <report_dir> <codex_lab_work_dir> [boot_seconds]
"""
import os, sys, time, subprocess as sp, signal, shlex
R, L = sys.argv[1], sys.argv[2]
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 600
OUT = os.path.join(R, '_work', 'emu')
log = os.path.join(OUT, 'console.poc.log')
pidfile = os.path.join(OUT, 'qemu.poc.pid')
q = ['qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a72', '-accel', 'tcg', '-smp', '4', '-m', '2048M',
     '-nodefaults', '-display', 'none', '-monitor', 'none', '-no-reboot',
     '-kernel', os.path.join(L, 'Image'), '-initrd', os.path.join(OUT, 'poc_full.cpio.gz'),
     '-append', 'console=ttyAMA0,115200 rdinit=/lab/init loglevel=4 panic=-1 net.ifnames=0',
     '-serial', 'file:' + log, '-pidfile', pidfile]


def stop(*a):
    raise SystemExit(130)


for s in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(s, stop)
print(time.strftime('%FT%T%z'), 'qemu version:', sp.run(['qemu-system-aarch64', '--version'], stdout=sp.PIPE, text=True).stdout.splitlines()[0], flush=True)
print(time.strftime('%FT%T%z'), shlex.join(q), flush=True)
p = sp.Popen(q, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=open(os.path.join(OUT, 'qemu.poc.stderr'), 'wb'))
try:
    print('pid', p.pid, flush=True)
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        if p.poll() is not None:
            break
        try:
            data = open(log, 'rb').read()
        except FileNotFoundError:
            data = b''
        if b'<<<POCDONE>>>' in data:
            time.sleep(4)
            break
        time.sleep(1)
    print(time.strftime('%FT%T%z'), 'marker seen:', b'<<<POCDONE>>>' in open(log, 'rb').read(), 'elapsed %.0fs' % (time.monotonic() - t0), 'running:', p.poll() is None, flush=True)
finally:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(8)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()
    print(time.strftime('%FT%T%z'), 'reaped PID', p.pid, 'exit', p.returncode, flush=True)
    if os.path.exists(pidfile):
        os.unlink(pidfile)
