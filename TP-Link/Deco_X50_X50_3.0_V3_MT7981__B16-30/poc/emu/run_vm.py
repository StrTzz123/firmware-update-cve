#!/usr/bin/env python3
"""Boot the Deco X50 lab image once, wait for the guest PoC marker, stop the VM.

Usage: python3 -I run_vm.py <work dir W> <out dir> [max seconds]
One QEMU at a time; loopback-only port forwards; always terminates QEMU.
(adapted from emulation_evidence/run-bridge.py)
"""
import datetime, json, os, shlex, signal, socket, subprocess, sys, time
from pathlib import Path

w, o = Path(sys.argv[1]), Path(sys.argv[2])
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 280
o.mkdir(parents=True, exist_ok=True)
console, observer = o / 'console.log', o / 'observer.log'


def freeport():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


ports = {80: freeport(), 443: freeport()}
net = 'user,id=nic,restrict=on,ipv6=off' + ''.join(
    f',hostfwd=tcp:127.0.0.1:{h}-10.0.2.15:{g}' for g, h in ports.items())
args = ['qemu-system-aarch64', '-machine', 'virt,gic-version=2', '-cpu', 'cortex-a53', '-m', '768M', '-smp', '2',
        '-accel', 'tcg,thread=multi', '-kernel', str(w / 'Image-virt'), '-initrd', str(w / 'initrd.gz'),
        '-append', 'console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init loglevel=7 panic=0',
        '-display', 'none', '-monitor', 'none', '-no-reboot',
        '-serial', f'file:{console}', '-serial', f'file:{observer}',
        '-netdev', net, '-device', 'virtio-net-pci,netdev=nic', '-device', 'virtio-rng-pci']


def iso():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def stop(sig, frame):
    raise SystemExit(128 + sig)


for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(sig, stop)
log = (o / 'run.log').open('a')


def note(*a):
    print(iso(), *a, flush=True)
    print(iso(), *a, file=log, flush=True)


result = {'start': iso(), 'ports_guest_to_loopback': ports, 'command': args}
t0 = time.monotonic()
with (o / 'qemu.log').open('wb') as err:
    p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=err, stderr=subprocess.STDOUT)
    note('pid', p.pid)
    (o / 'pid.txt').write_text(str(p.pid) + '\n')
    try:
        why = 'time limit'
        while p.poll() is None:
            if observer.exists() and b'=== LAB PoC done ===' in observer.read_bytes():
                why = 'guest PoC marker seen'
                break
            if time.monotonic() - t0 >= limit:
                break
            time.sleep(1)
        time.sleep(3)
    finally:
        running = p.poll() is None
        if running:
            p.terminate()
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        result.update(pid=p.pid, exit_code=p.returncode, terminated_by_runner=running,
                      elapsed_s=round(time.monotonic() - t0, 2), end=iso(), stopped_because=why)
        (o / 'run.json').write_text(json.dumps(result, indent=2) + '\n')
        note('end', p.returncode, 'elapsed', result['elapsed_s'], 'stopped:', why, 'terminated by runner', running)
