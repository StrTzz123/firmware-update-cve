#!/usr/bin/env python3
"""Boot the QTECH QWP-86 user space in qemu-system-aarch64 (virt, TCG) and drive the lab PoC.

One VM at a time; slirp with restrict=on (the guest cannot reach anything beyond the two
ports forwarded to 127.0.0.1); no disk; QEMU is terminated by this script.

usage: run_vm.py <out_dir> <kernel> <initramfs.cpio> <forged.bin>
"""
import datetime
import hashlib
import json
import os
import re
import shlex
import signal
import socket
import subprocess as sp
import sys
import time

out, kernel, initrd, forged = sys.argv[1:5]
out = os.path.abspath(out)
os.makedirs(out, exist_ok=True)
forged_md5 = hashlib.md5(open(forged, 'rb').read()).hexdigest()


def log(*a):
    print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'), *a, flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


ports = {80: free_port(), 443: free_port()}
guest = '10.0.2.15'
net = 'user,id=lab,restrict=on,ipv6=off' + ''.join(
    f',hostfwd=tcp:127.0.0.1:{h}-{guest}:{p}' for p, h in ports.items())
args = ['qemu-system-aarch64', '-machine', 'virt', '-cpu', 'cortex-a53', '-smp', '4', '-m', '1024',
        '-accel', 'tcg,thread=multi', '-no-user-config', '-nodefaults', '-no-reboot',
        '-display', 'none', '-monitor', 'none', '-serial', 'stdio', '-pidfile', f'{out}/qemu.pid',
        '-kernel', kernel, '-initrd', initrd,
        '-append', 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1',
        '-netdev', net, '-device', 'virtio-net-device,netdev=lab,mac=52:54:00:16:12:01']
console = f'{out}/console.log'
log('qemu', shlex.join(args))
open(f'{out}/ports.json', 'w').write(json.dumps({'host': '127.0.0.1', 'guest': guest,
                                                 'guest_to_host': ports}, indent=2) + '\n')


def curl(label, path, save=None, tls=False):
    """GET <path> on the forwarded guest port; no credentials are ever sent."""
    url = f"{'https' if tls else 'http'}://127.0.0.1:{ports[443 if tls else 80]}{path}"
    cmd = ['curl', '-q', '--noproxy', '*', '--http1.1', '--connect-timeout', '5', '--max-time', '240',
           '-sS', '-H', 'Host: ' + guest, '-H', 'Connection: close']
    if tls:
        cmd += ['-k']
    if save:
        cmd += ['-o', save, '-D', f'{out}/{label}.headers', '-w', 'http_code=%{http_code} bytes=%{size_download}\n']
    else:
        cmd += ['-i', '--raw']
    cmd += [url]
    log('curl', shlex.join(cmd))
    res = sp.run(cmd, stdout=sp.PIPE, stderr=sp.PIPE)
    if not save:
        open(f'{out}/{label}.http', 'wb').write(res.stdout)
    open(f'{out}/{label}.stderr', 'wb').write(res.stderr)
    note = (f'$ {shlex.join(cmd)}\n[curl exit={res.returncode}]\n' + res.stdout.decode('latin1')
            + '\n[stderr] ' + res.stderr.decode('latin1'))
    open(f'{out}/http.log', 'a').write(note + '\n\n')
    log(label, 'exit', res.returncode, res.stdout[:80].splitlines()[:1], res.stderr[:120])
    return res.stdout


def stop(sig, frame):
    raise SystemExit(128 + sig)


for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, stop)

start = time.monotonic()
done = set()
try:
    with open(console, 'wb') as so, open(f'{out}/qemu.stderr.log', 'wb') as se:
        vm = sp.Popen(args, stdin=sp.DEVNULL, stdout=so, stderr=se, start_new_session=True)
        log('pid', vm.pid)
        while vm.poll() is None:
            time.sleep(2)
            elapsed = time.monotonic() - start
            buf = open(console, 'rb').read()
            if 'root' not in done and elapsed >= 60 and b'==POC BEGIN==' in buf:
                curl('root', '/')
                curl('luci', '/cgi-bin/luci/')
                curl('tls-root', '/', tls=True)
                done.add('root')
            if 'share' not in done and b'==POC SHARE READY==' in buf:
                raw = curl('share-get', '/fw_selfupgrade.bin', save=f'{out}/fw_selfupgrade.download.bin')
                got = hashlib.md5(open(f'{out}/fw_selfupgrade.download.bin', 'rb').read()).hexdigest()
                head = open(f'{out}/share-get.headers', 'rb').read().decode('latin1')
                verdict = f'downloaded md5={got} forged md5={forged_md5} identical={got == forged_md5}\n'
                open(f'{out}/share_http.log', 'w').write(head + '\n' + raw.decode('latin1') + verdict)
                log('unauthenticated GET /fw_selfupgrade.bin:', verdict.strip())
                done.add('share')
            if b'upgrade exit=' in buf or b'==POC END==' in buf:
                if 'upg' not in done:
                    log('upgrade step reached; collecting for 45 more seconds')
                    done.add('upg')
                    deadline = time.monotonic() + 45
                    while vm.poll() is None and time.monotonic() < deadline:
                        time.sleep(2)
                    break
            if elapsed >= 480:
                log('timeout')
                break
        log('console markers:', {k: (k.encode() in open(console, 'rb').read()) for k in
                                 ('==POC BEGIN==', '==POC SHARE READY==', 'upgrade exit=', '==POC END==')})
finally:
    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)
    if vm.poll() is None:
        log('terminating own QEMU', vm.pid)
        vm.terminate()
        try:
            vm.wait(timeout=10)
        except sp.TimeoutExpired:
            vm.kill()
            vm.wait()
    log('QEMU exit', vm.returncode, 'elapsed', round(time.monotonic() - start, 2))
