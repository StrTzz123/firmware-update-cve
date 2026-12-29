#!/usr/bin/env python3
"""B12-09 full-system emulation PoC runner (one VM at a time, loopback port forwards only).

Builds an initramfs from the vendor rootfs (unchanged) + a small /b12 observer segment, boots
qemu-system-arm (virt) with the harness kernel, waits for the vendor goahead HTTP listener and then
drives the default-credential PoC over HTTP from the host through 127.0.0.1 hostfwd.
Everything is written under report_dir/_work/emu/.
"""
import http.client, json, os, re, shlex, socket, struct, subprocess, sys, time
from pathlib import Path

S = Path(__file__).resolve().parent
RD = Path(os.environ.get('REPORT_DIR', S.parent.parent))
W = Path(os.environ.get('WORK_DIR', RD / '_work'))
E = S if (S / 'flash-board.c').exists() else (RD / 'emulation_evidence')
OUT = W / 'emu'
OUT.mkdir(parents=True, exist_ok=True)
ENV = dict(os.environ, PATH=os.path.expanduser('~/.local/go/bin') + ':' + os.path.expanduser('~/.conda/envs/iotverify/bin') + ':' + os.environ['PATH'])
KD = Path.home() / 'datasets/kernels/arm_virt'


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, env=ENV, **kw)


def build():
    if not (W / 'rootfs').is_dir():
        raise FileNotFoundError(f'Missing extracted vendor SquashFS at {W / "rootfs"} (see poc/emu/README.md)')
    b12 = W / 'extra/b12'
    b12.mkdir(parents=True, exist_ok=True)
    for mod in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
        sh(f'cp "{KD}/modules/{mod}.ko" "{b12}/"')
    (b12 / 'fake').mkdir(exist_ok=True)
    sh(f'cp "{S}/init.sh" "{S}/observe.sh" "{b12}/"; chmod +x "{b12}"/*.sh')
    sh(f'cp "{S}/fake/reboot" "{b12}/fake/"; chmod +x "{b12}/fake/reboot"')
    r = sh('clang --target=arm-linux-gnueabi -march=armv7-a -mfloat-abi=soft -fPIC -O2 -nostdlib -fno-stack-protector '
           f'-fuse-ld=lld -shared -Wl,--hash-style=sysv,-soname,flash.so -o "{b12}/flash.so" "{E}/flash-board.c"',
           capture_output=True, text=True)
    (OUT / 'flash-build.txt').write_text(r.stdout + r.stderr + f'clang rc={r.returncode}\n')

    def record(name, ino, mode, major, minor):
        name = name.encode() + b'\0'
        f = [ino, mode, 0, 0, 1, 0, 0, 0, 0, major, minor, len(name), 0]
        b = b'070701' + b''.join(b'%08x' % i for i in f) + name
        return b + b'\0' * (-len(b) % 4)
    (W / 'console.cpio').write_bytes(record('dev/console', 1, 0o020600, 5, 1) + record('dev/null', 2, 0o020666, 1, 3)
                                     + record('TRAILER!!!', 0, 0, 0, 0))
    r = sh(f'( cd "{W}/rootfs" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet; '
           f'cat "{W}/console.cpio"; cd "{W}/extra" && find b12 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) '
           f'| gzip -1n > "{W}/firmware.cpio.gz"', capture_output=True, text=True)
    (OUT / 'build.txt').write_text(r.stdout + r.stderr + f'cpio/gzip rc={r.returncode}\n')
    return (W / 'firmware.cpio.gz').stat().st_size


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def hreq(port, method, path, body=None, headers=None, cookies=None):
    import http.client as _hc
    c = _hc.HTTPConnection('127.0.0.1', port, timeout=45)
    h = {'Host': '192.168.1.2', 'Connection': 'close', 'User-Agent': 'poc-b12-09'}
    if headers:
        h.update(headers)
    if cookies:
        h['Cookie'] = '; '.join(f'{k}={v}' for k, v in cookies.items())
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    setc = r.msg.get_all('Set-Cookie') or []
    hdrs = r.getheaders()
    c.close()
    return r.status, r.reason, hdrs, setc, data


def show(log, title, port, method, path, body=None, headers=None, cookies=None, maxb=1400):
    t0 = time.time()
    try:
        st, reason, hdrs, setc, data = hreq(port, method, path, body, headers, cookies)
    except Exception as ex:   # noqa
        log.write(f'\n### {title}\n> {method} {path}  -> ERROR {ex!r}\n')
        return None, None, None
    ms = (time.time() - t0) * 1000
    log.write(f'\n### {title}\n> {method} {path} HTTP/1.1\n')
    h = {'Host': '192.168.1.2'}
    if headers:
        h.update(headers)
    if cookies:
        h['Cookie'] = '; '.join(f'{k}={v}' for k, v in cookies.items())
    for k, v in h.items():
        log.write(f'> {k}: {v}\n')
    if body is not None:
        log.write(f'> (request body, {len(body)} bytes)\n')
        if len(body) <= 400:
            log.write(body.decode('latin1').replace('\r\n', '\n') + '\n')
    log.write(f'< HTTP {st} {reason}  [{len(data)} body bytes, {ms:.0f} ms]\n')
    for k, v in hdrs:
        log.write(f'< {k}: {v}\n')
    txt = data[:maxb].decode('latin1', 'replace')
    log.write('<--- body ---\n' + txt + ('\n<--- (truncated) ---' if len(data) > maxb else '') + '\n')
    return st, data, setc


def main():
    size = build()
    p80, p443, p80b, p443b = free_port(), free_port(), free_port(), free_port()
    net = (f'user,id=n0,restrict=on,net=192.168.1.0/24,host=192.168.1.1,'
           f'hostfwd=tcp:127.0.0.1:{p80}-192.168.1.2:80,hostfwd=tcp:127.0.0.1:{p443}-192.168.1.2:443,'
           # the guest's udhcpc may take a lease from slirp's built-in DHCP server (first offer = net+15)
           f'hostfwd=tcp:127.0.0.1:{p80b}-192.168.1.15:80,hostfwd=tcp:127.0.0.1:{p443b}-192.168.1.15:443')
    cmd = ['qemu-system-arm', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '512', '-smp', '1',
           '-nodefaults', '-display', 'none', '-monitor', 'none', '-serial', 'stdio', '-no-reboot',
           '-kernel', str(KD / 'vmlinuz-6.1.0-50-armmp'), '-initrd', str(W / 'firmware.cpio.gz'), '-append',
           'console=ttyAMA0,115200 rdinit=/b12/init.sh rootfstype=ramfs loglevel=7 panic=0',
           '-netdev', net, '-device', 'virtio-net-device,netdev=n0,mac=52:54:00:12:34:56',
           '-netdev', 'user,id=n1,restrict=on,net=10.1.0.0/24', '-device', 'virtio-net-device,netdev=n1,mac=52:54:00:12:34:57',
           '-netdev', 'user,id=n2,restrict=on,net=10.2.0.0/24', '-device', 'virtio-net-device,netdev=n2,mac=52:54:00:12:34:58',
           '-pidfile', str(OUT / 'qemu.pid')]
    (OUT / 'qemu.txt').write_text(shlex.join(cmd) + '\n')
    st = {'initramfs_bytes': size, 'host_port_80': p80, 'host_port_443': p443, 'host_port_80_alt': p80b, 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    t0 = time.monotonic()
    log = open(OUT / 'runner_note.txt', 'w')
    log.write('# PoC transcript is written by poc_manual.py (poc_log_min.txt / poc_log_ctl.txt / poc_log_extra.txt)\n')
    try:
        with open(OUT / 'console.log', 'wb') as con, open(OUT / 'qemu.stderr', 'wb') as err:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=con, stderr=err, cwd=str(W))
            st['pid'] = proc.pid
            ready = False
            while time.monotonic() - t0 < 760 and proc.poll() is None:
                buf = (OUT / 'console.log').read_bytes().replace(b'\r', b'')
                blocks = buf.split(b'[B12] tick ')[1:]
                ready = any(b'0.0.0.0:80 ' in bl.split(b'[B12] tick')[0][:6000] and b'LISTEN' in bl for bl in blocks)
                if ready:
                    break
                time.sleep(2)
            st['ready'] = ready
            st['ready_after_s'] = round(time.monotonic() - t0, 1)
            st['ready_source'] = 'guest netstat via serial console (tick block showing 0.0.0.0:80 LISTEN)'
            if ready:
                time.sleep(20)          # let the vendor init chain settle; no HTTP probes are sent before this
                # pick the forward that matches the address br0 currently has in the guest (serial console tick)
                buf = (OUT / 'console.log').read_bytes().replace(b'\r', b'')
                last = buf.split(b'[B12] tick ')[-1]
                m = re.search(rb'  br0 addr: (\d+\.\d+\.\d+\.\d+)', last)
                st['guest_br0_addr'] = m.group(1).decode() if m else None
                if m and m.group(1) == b'192.168.1.15':
                    p80 = p80b
                st['poc_target'] = '127.0.0.1:%d' % p80
                pyd = sys.executable
                for steps in ('final',):
                    r = subprocess.run([pyd, '-I', str(S / ('poc_final.py' if steps == 'final' else 'poc_manual.py')), str(p80), st.get('guest_br0_addr') or '192.168.1.2'], capture_output=True, text=True,
                                       env=dict(ENV, PYTHONDONTWRITEBYTECODE='1'), timeout=1500)
                    (OUT / ('poc_%s.log' % steps)).write_text(r.stdout + r.stderr + '\nrc=%s\n' % r.returncode)
                    print(steps, 'rc=%s' % r.returncode, r.stdout[-700:], flush=True)
            time.sleep(32)          # let the guest observer print one more status block (incl. the wlogin syslog line)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        log.close()
        st['qemu_rc'] = proc.returncode
        st['elapsed_s'] = round(time.monotonic() - t0, 1)
        st['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
        (OUT / 'result.json').write_text(json.dumps(st, indent=2) + '\n')
        print(json.dumps(st, indent=2))
    pg = subprocess.run(f'pgrep -a qemu-system | grep -F "{OUT}"', shell=True, capture_output=True, text=True)
    own = subprocess.run(f'pgrep -a qemu-system | grep -F "VigorAP_918R__B12-09" | grep -v grep', shell=True, capture_output=True, text=True)
    (OUT / 'pgrep.after.txt').write_text('qemu-system processes of this report_dir: %r\n' % own.stdout)
    (OUT / 'pgrep.after.txt').write_text(pg.stdout)
    print('qemu-system processes left:', repr(pg.stdout.strip()))


if __name__ == '__main__':
    main()
