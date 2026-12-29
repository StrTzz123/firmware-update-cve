#!/usr/bin/env python3
"""Boot the TEW-921DAP 2.17B02 user space full-system (qemu-system-aarch64 virt, TCG) and run the guest PoC.

One VM at a time; the only network is slirp with restrict=on (guest<->host loopback only).
Guest output is read from the virtio-serial observer file. Everything is written under <out_dir>.
The fake update server listens on host loopback port 18443: slirp exposes host loopback services to
the guest under the "host" address 192.168.10.2 with the same port number.
Default: slirp restrict=on (no outbound connectivity at all; the auto-update step then fails with
"download ... failed", which is a harness limitation, see emulation_evidence/poc_run2_restrict_drop).
POC_NETNS=1 (run_in_netns.sh): the whole run executes inside "unshare -Urn", a network namespace
that only has loopback, so restrict=off lets the guest reach our loopback server and nothing else.

usage: python3 -I run_vm.py <work_dir> <out_dir> <scripts_dir> <www_dir> <cert> <key>
  work_dir holds the kernel Image, initrd.cpio
"""
import datetime
import hashlib
import json
import os
import shlex
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path

w, out, scripts, www, cert, key = map(Path, sys.argv[1:7])
out.mkdir(parents=True, exist_ok=True)
K = w / 'dl/openwrt-22.03.7-armvirt-64-Image'
FW = w / 'archive/TEW921DAP_FW2.17B02.bin'


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def interrupt(*_):
    raise KeyboardInterrupt


for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, interrupt)

sport = 18443                                       # fixed port, see module docstring
probe_sock = socket.socket()
probe_sock.bind(('127.0.0.1', sport))               # fail early if the port is taken
probe_sock.close()
socks = [socket.socket() for i in range(2)]
for s in socks:
    s.bind(('127.0.0.1', 0))
ports = {g: s.getsockname()[1] for g, s in zip((80, 443), socks)}
for s in socks:
    s.close()
ip = '192.168.10.100'
netns = os.environ.get('POC_NETNS') == '1'    # set by run_in_netns.sh: we run inside "unshare -Urn" (loopback only)
net = 'user,id=n0,restrict=%s,ipv6=off,net=192.168.10.0/24,host=192.168.10.2,dhcpstart=' % ('off' if netns else 'on') + ip
for guest, host in ports.items():
    net += f',hostfwd=tcp:127.0.0.1:{host}-{ip}:{guest}'
srv = sp.Popen([sys.executable, '-I', str(scripts / 'fake_autofw_server.py'), str(www), str(cert), str(key),
                str(out / 'server.log'), str(sport)], stdin=sp.DEVNULL, stdout=(out / 'server.stderr').open('wb'),
               stderr=sp.STDOUT)
for _ in range(50):
    if (out / 'server.log').is_file() and 'listening' in (out / 'server.log').read_text():
        break
    time.sleep(0.2)

cmd = ['qemu-system-aarch64', '-machine', 'virt', '-cpu', 'cortex-a57', '-accel', 'tcg',
       '-m', '1536M', '-smp', '2', '-display', 'none', '-monitor', 'none', '-no-reboot', '-nodefaults',
       '-serial', 'file:' + str(out / 'console.log'),
       '-serial', 'unix:' + str(out / 'com2.sock') + ',server=on,wait=off',
       '-chardev', 'file,id=log,path=' + str(out / 'guest.log'),
       '-device', 'virtio-serial-device', '-device', 'virtserialport,chardev=log,name=lab.log',
       '-netdev', net, '-device', 'virtio-net-device,netdev=n0,mac=52:54:00:14:17:01',
       '-device', 'virtio-rng-device',
       '-kernel', str(K), '-initrd', str(w / 'initrd.cpio'),
       '-append', 'console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/lab/early.sh loglevel=7 panic=5']
(out / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')
meta = {'start': stamp(), 'guest_ip': ip, 'guest_to_host_localhost': {str(k): v for k, v in ports.items()},
        'fake_update_server': 'https://127.0.0.1:%d (self-signed CN=www.trendnet.com), guest reaches it as https://192.168.10.2:18443' % sport,
        'kernel': {'path': str(K), 'sha256': hashlib.sha256(K.read_bytes()).hexdigest()},
        'vendor_image_sha256': hashlib.sha256(FW.read_bytes()).hexdigest(), 'probes': []}


def save():
    (out / 'run.json').write_text(json.dumps(meta, indent=2) + '\n')


def probe(proto, path, label):
    url = f'{proto}://127.0.0.1:{ports[80 if proto == "http" else 443]}{path}'
    curl = ['curl', '-q', '--noproxy', '*', '-sS', '--http1.1', '--connect-timeout', '3', '--max-time', '10', '-i',
            '-H', 'Host: ' + ip, '-H', 'Connection: close'] + (['-k'] if proto == 'https' else []) + [url]
    cp = sp.run(curl, capture_output=True)
    (out / (label + '.http')).write_bytes(cp.stdout)
    meta['probes'].append({'at': stamp(), 'label': label, 'command': shlex.join(curl), 'exit': cp.returncode,
                           'bytes': len(cp.stdout), 'status': cp.stdout.split(b'\r\n', 1)[0][:64].decode('latin1'),
                           'error': cp.stderr.decode(errors='replace')})
    save()


t0 = time.monotonic()
meta['probes_done'] = False
with (out / 'qemu.log').open('wb') as log:
    p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT)
    try:
        meta['pid'] = p.pid
        save()
        last_size, last_change = 0, time.monotonic()
        while p.poll() is None and time.monotonic() - t0 < 600:
            size = (out / 'guest.log').stat().st_size if (out / 'guest.log').is_file() else 0
            data = (out / 'guest.log').read_bytes() if size else b''
            if size != last_size:
                last_size, last_change = size, time.monotonic()
            if b'@@POC-END' in data and not meta['probes_done']:
                probe('http', '/', 'http-root')
                probe('http', '/main.html', 'main')
                meta['probes_done'] = True
            if b'@@POC-END2' in data:
                meta['stop'] = 'guest PoC finished'
                break
            if time.monotonic() - last_change > 150:
                meta['stop'] = 'no guest output for 150 s'
                break
            time.sleep(2)
        meta['last_stage_seconds'] = round(time.monotonic() - t0, 1)
    finally:
        if p.poll() is None:
            meta.setdefault('stop', 'SIGTERM sent to own QEMU')
            p.terminate()
            try:
                p.wait(10)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
                meta['stop'] = 'SIGKILL after 10 s'
        else:
            meta['stop'] = 'QEMU exited by itself (returncode %d)' % p.returncode
        srv.terminate()
        try:
            srv.wait(5)
        except sp.TimeoutExpired:
            srv.kill()
        meta.update(end=stamp(), returncode=p.returncode, elapsed_s=round(time.monotonic() - t0, 1))
        save()
        print(json.dumps(meta, indent=2))
