#!/usr/bin/env python3
"""Boot the Fanvil X7 vendor rootfs in qemu-system-arm (recovery / POST mode) and send PoC requests.

usage: vm_poc.py --tag TAG --cpio INITRD --out OUTDIR --plan PLAN.json [--console-cmds FILE]

PLAN.json is a list of {"name","method","path"[,"image"|"garbage"]} requests. POST bodies are
multipart/form-data exactly like webroot/html/ota.html sends them (part "filename",
Content-Type application/octet-stream). No credential is ever sent.
Exactly one QEMU process is started and it is terminated in the finally block. Every HTTP exchange
is stored as raw bytes in OUTDIR/<n>_<name>.http, the serial console in OUTDIR/console.log and a
JSON summary in OUTDIR/result.json.
"""
import argparse, http.client, json, os, pathlib, signal, socket, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument('--tag', required=True)
ap.add_argument('--cpio', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--plan', required=True)
ap.add_argument('--console-cmds')
ap.add_argument('--boot-timeout', type=int, default=150)
ap.add_argument('--guest', default='192.168.1.179')
args = ap.parse_args()

out = pathlib.Path(args.out)
out.mkdir(parents=True, exist_ok=True)
kernel = pathlib.Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
plan = json.load(open(args.plan))

s = socket.socket()
s.bind(('127.0.0.1', 0))
host_port = s.getsockname()[1]
s.close()
net = 'user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:%d-%s:8080' % (
    host_port, args.guest)
cmd = ['/usr/bin/qemu-system-arm', '-name', 'B10-17-' + args.tag, '-no-user-config', '-nodefaults',
       '-display', 'none', '-monitor', 'none', '-serial', 'stdio', '-no-reboot', '-accel', 'tcg',
       '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '512M', '-smp', '1',
       '-kernel', str(kernel), '-initrd', str(pathlib.Path(args.cpio).resolve()),
       '-append', 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/lab-init panic=-1',
       '-netdev', net, '-device', 'virtio-net-device,netdev=n0,mac=52:54:00:10:17:01']
(out / 'qemu.argv').write_text(' \\\n  '.join(cmd) + '\n')
result = {'tag': args.tag, 'host_port': host_port, 'qemu': cmd, 'probes': []}
start = time.monotonic()


def stop(*_):
    raise SystemExit(128)


for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig, stop)


def console_text():
    return (out / 'console.log').read_bytes().decode('latin1')


def wait_http(timeout):
    """True once the guest's TCP 8080 answers with an HTTP status line (slirp accepts earlier)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end and p.poll() is None:
        try:
            c = http.client.HTTPConnection('127.0.0.1', host_port, timeout=5)
            c.request('GET', '/', headers={'Host': args.guest})
            r = c.getresponse()
            r.read()
            c.close()
            return True
        except Exception:
            time.sleep(1)
    return False


def multipart(image, boundary=b'----B1017pocboundary'):
    pre = (b'--' + boundary + b'\r\nContent-Disposition: form-data; name="filename"; filename="poc.z"\r\n'
           b'Content-Type: application/octet-stream\r\n\r\n')
    path = out / ('body_%s.bin' % pathlib.Path(image).name)
    with open(path, 'wb') as o, open(image, 'rb') as i:
        o.write(pre)
        while True:
            b = i.read(1 << 20)
            if not b:
                break
            o.write(b)
        o.write(b'\r\n--' + boundary + b'--\r\n')
    return str(path), 'multipart/form-data; boundary=' + boundary.decode()


def exchange(spec):
    n = len(result['probes']) + 1
    rec = {'n': n, 'name': spec['name'], 'method': spec['method'], 'path': spec['path'],
           'credentials_sent': False}
    t0 = time.monotonic()
    raw = b''
    try:
        c = http.client.HTTPConnection('127.0.0.1', host_port, timeout=spec.get('timeout', 120))
        c.blocksize = 65536
        headers = {'Host': args.guest}
        body = None
        if spec.get('image') or spec.get('garbage'):
            image = spec.get('image')
            if not image:
                image = str(out / 'garbage.bin')
                open(image, 'wb').write(b'A' * int(spec['garbage']))
            body, headers['Content-Type'] = multipart(image)
            headers['Content-Length'] = str(os.path.getsize(body))
        c.request(spec['method'], spec['path'], body=open(body, 'rb') if body else None, headers=headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        head = ('HTTP/1.0 %d %s\r\n' % (r.status, r.reason)).encode() + ''.join(
            '%s: %s\r\n' % (k, v) for k, v in r.getheaders()).encode() + b'\r\n'
        raw = head + data
        rec.update(status=r.status, headers=dict(r.getheaders()), body_bytes=len(data),
                   body=data.decode('latin1'))
    except Exception as e:  # keep the failure as evidence
        rec['error'] = '%s: %s' % (type(e).__name__, e)
    rec['seconds'] = round(time.monotonic() - t0, 2)
    (out / ('%d_%s.http' % (n, spec['name']))).write_bytes(raw)
    result['probes'].append(rec)
    print('PROBE %d %-14s %-4s -> %s %s bytes %.1fs %s' % (
        n, spec['name'], spec['method'], rec.get('status'), rec.get('body_bytes'), rec['seconds'],
        rec.get('error', '')), flush=True)


def console_run(lines, marker='LABDONE'):
    """Type commands into the guest's serial console (inittab: ttyAMA0::askfirst:/bin/sh --login)."""
    try:
        time.sleep(2)
        p.stdin.write(b'\n')
        p.stdin.flush()
        time.sleep(5)
        for line in lines:
            p.stdin.write(line.encode() + b'\n')
            p.stdin.flush()
            time.sleep(2)
        end = time.monotonic() + 40
        while time.monotonic() < end and p.poll() is None:
            if console_text().count(marker) >= 2:
                return True
            time.sleep(1)
    except Exception as e:
        result['console_error'] = str(e)
    return False


p = None
try:
    with (out / 'console.log').open('wb') as serial, (out / 'qemu.log').open('wb') as err:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=serial, stderr=err)
        result['pid'] = p.pid
        try:
            ok = wait_http(args.boot_timeout)
            result['http_ready'] = ok
            result['http_ready_after_s'] = round(time.monotonic() - start, 2)
            print('HTTP ready' if ok else 'HTTP NOT ready', result['http_ready_after_s'], 's', flush=True)
            if ok:
                for spec in plan:
                    exchange(spec)
            if args.console_cmds:
                lines = [l.rstrip('\n') for l in open(args.console_cmds) if l.strip()]
                result['console_marker_seen'] = console_run(lines)
            time.sleep(3)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            result['qemu_exit'] = p.returncode
finally:
    result['elapsed_s'] = round(time.monotonic() - start, 2)
    (out / 'result.json').write_text(json.dumps(result, indent=1) + '\n')
    print('DONE', result['elapsed_s'], 's, qemu exit', result.get('qemu_exit'), flush=True)
