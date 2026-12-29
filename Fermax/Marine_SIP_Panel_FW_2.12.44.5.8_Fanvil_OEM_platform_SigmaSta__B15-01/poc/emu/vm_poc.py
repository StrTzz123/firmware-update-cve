"""One QEMU child per invocation, RAM only. Boots the vendor rootfs (maintenance-key variant),
then sends HTTP PoC requests from the host through the hostfwd port and records everything.

usage: python -I vm_poc.py --cpio <initramfs.cpio> --out <dir> --plan <plan.json> [--tag NAME]

plan.json
  {"guest_before":  ["sh cmd", ...],            # run on the serial console shell before the requests
   "requests": [{"name": "orig", "method": "POST", "url": "/cgi-bin/ota-upgrade-cgi?page=upgrade&action=submit",
                 "file": "/path/to/img.z", "max_time": 600, "headers": ["..."]}, ...],
   "guest_after": ["sh cmd", ...]}

Host ports are bound to 127.0.0.1 only and are valid while this VM lives. No credentials,
Cookies or Authorization headers are ever sent.
"""
import sys, os, json, time, socket, shlex, signal, subprocess as sp
from pathlib import Path

ap = sys.argv[1:]
def opt(name, default=None):
    return ap[ap.index(name) + 1] if name in ap else default
cpio = Path(opt('--cpio')).resolve(); out = Path(opt('--out')).resolve(); plan = json.loads(Path(opt('--plan')).resolve().read_text())
tag = opt('--tag', 'run')
out.mkdir(parents=True, exist_ok=True)
kernel = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
log = out / 'console.log'
GUEST_IP = '192.168.1.179'

def allocate():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]
ports = {80: allocate(), 8080: allocate()}
assert len(set(ports.values())) == len(ports)
net = ('user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,' +
       ','.join(f'hostfwd=tcp:127.0.0.1:{h}-{GUEST_IP}:{g}' for g, h in ports.items()) +
       ',dhcpstart=' + GUEST_IP)
cmd = ['qemu-system-arm', '-name', 'B15-01-' + tag, '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '512',
       '-no-reboot', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
       '-kernel', str(kernel), '-initrd', str(cpio),
       '-append', 'console=ttyAMA0,115200 rdinit=/init panic=1',
       '-netdev', net, '-device', 'virtio-net-device,netdev=n0', '-device', 'virtio-rng-device']
(out / 'argv.txt').write_text(shlex.join(cmd) + '\n')
(out / 'forwards.json').write_text(json.dumps(ports, indent=2) + '\n')
summary = {'tag': tag, 'ports': ports, 'qemu': shlex.join(cmd), 'steps': []}

def say(*a):
    print(*a, flush=True)
def interrupted(*_):
    raise InterruptedError()
signal.signal(signal.SIGHUP, interrupted)
signal.signal(signal.SIGTERM, interrupted)

def wait_for(marker, seconds, start=0):
    until = time.monotonic() + seconds
    while time.monotonic() < until and proc.poll() is None:
        if marker in log.read_bytes()[start:]:
            return True
        time.sleep(0.25)
    return False

def send(s):
    proc.stdin.write((s + '\n').encode()); proc.stdin.flush()

def guest(cmds, label):
    """Run shell commands on the vendor serial console (inittab: ::respawn:-/bin/sh)."""
    start = log.stat().st_size
    time.sleep(0.5)
    send('echo BEGIN_%s; %s; echo END_%s' % (label, '; '.join(cmds), label))
    ok = wait_for(('END_%s' % label).encode(), 20, start)
    time.sleep(1.0)
    data = log.read_bytes()[start:]
    (out / ('guest_%s.txt' % label)).write_bytes(data)
    return ok

def tcp_ready(port, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until and proc.poll() is None:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=2):
                return True
        except OSError:
            time.sleep(0.5)
    return False

def request(r):
    name = r['name']
    url = 'http://127.0.0.1:%d%s' % (ports[r.get('port', 8080)], r['url'])
    c = ['curl', '-sS', '-m', str(r.get('max_time', 600)), '-H', 'Expect:', '-o', str(out / (name + '.http')),
         '-D', str(out / (name + '.hdr'))]
    for h in r.get('headers', []):
        c += ['-H', h]
    if r['method'] == 'POST':
        c += ['-F', 'filename=@%s;type=application/octet-stream' % r['file']]
    c += ['-w', '%{http_code} %{size_download} %{time_total}', url]
    start = log.stat().st_size
    t0 = time.monotonic()
    p = sp.run(c, capture_output=True, text=True)
    dt = time.monotonic() - t0
    time.sleep(1.5)
    (out / (name + '.console.txt')).write_bytes(log.read_bytes()[start:])
    (out / (name + '.curl.txt')).write_text(
        ' '.join(shlex.join(c).split(' -w ')[0:1]) + '\n$ ' + shlex.join(c) + '\n' + p.stdout + '\n' + p.stderr)
    body = (out / (name + '.http')).read_bytes() if (out / (name + '.http')).exists() else b''
    step = {'name': name, 'curl_rc': p.returncode, 'stat': p.stdout.strip(), 'seconds': round(dt, 3),
            'body_bytes': len(body), 'body_sha1': __import__('hashlib').sha1(body).hexdigest(),
            'curl': shlex.join(c), 'sent_bytes': os.path.getsize(r['file']) if r.get('file') else 0}
    summary['steps'].append(step)
    say(name, 'rc=%d' % p.returncode, p.stdout.strip(), 'body=%d' % len(body))
    return step

with log.open('wb') as stream, (out / 'qemu.stderr').open('wb') as err:
    proc = sp.Popen(cmd, stdin=sp.PIPE, stdout=stream, stderr=err)
    code = 0
    try:
        summary['qemu_pid'] = proc.pid
        say('vm pid', proc.pid, 'ports', ports)
        t0 = time.monotonic()
        ready = wait_for(b'rc init done', 90)
        summary['rcS_done_s'] = round(time.monotonic() - t0, 3)
        say('rcS completed:', ready)
        if not ready:
            code = 3
        listening = tcp_ready(ports[8080], 40)
        summary['port8080_ready'] = listening
        say('tcp 8080 (host %d) ready:' % ports[8080], listening)
        if plan.get('guest_before'):
            guest(plan['guest_before'], 'before')
        if listening:
            for r in plan['requests']:
                request(r)
        else:
            code = 4
        if plan.get('guest_after'):
            guest(plan['guest_after'], 'after')
        with (out / 'host_ss.txt').open('wb') as f:
            sp.run(['ss', '-lntp', 'sport', '=', ':%d' % ports[8080]], stdout=f, stderr=f)
        send('poweroff -f')
        try:
            proc.wait(timeout=15)
        except sp.TimeoutExpired:
            pass
    except InterruptedError:
        code = 9
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except sp.TimeoutExpired:
                proc.kill(); proc.wait()
        summary['qemu_exit'] = proc.returncode
        summary['power_down_seen'] = b'Power down' in log.read_bytes()
        (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        say('QEMU exit', proc.returncode, 'power down:', summary['power_down_seen'])
sys.exit(code)
