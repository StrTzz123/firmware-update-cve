#!/usr/bin/env python3
"""One foreground QEMU VM for the B02-03 emulation PoC (Level 1, full system).

The firmware is aarch64 (Qualcomm IPQ6018) and the server harness has no arm64 kernel and no
IPQ6018 machine model, so the vendor rootfs is booted as an initramfs on the Debian arm64
netboot kernel (recipe first established in the Codex run recorded in emulation_evidence/).
QEMU user-mode networking, restrict=on, only guest TCP/80 forwarded to 127.0.0.1.

usage: vm.py <workdir> <outdir> <image-to-upload> <reset 0|1> [upload-mode]
  upload-mode "multipart" (what the web UI sends)  [default]
  upload-mode "none"       (boot + GET / only)
Writes console.log, HTTP response files and result.json into <outdir>.
"""
import datetime as dt, hashlib, json, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path

W = Path(sys.argv[1]).resolve(); O = Path(sys.argv[2]).resolve(); IMG = Path(sys.argv[3]).resolve()
RESET = sys.argv[4]; MODE = sys.argv[5] if len(sys.argv) > 5 else 'multipart'
O.mkdir(parents=True, exist_ok=True)
GUEST = '192.168.76.10'


def now(): return dt.datetime.now().astimezone().isoformat()


def stop(*a): raise SystemExit(2)


for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM): signal.signal(s, stop)

with socket.socket() as s:
    s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
base = f'http://127.0.0.1:{port}'
cmd = ['qemu-system-aarch64', '-machine', 'virt,gic-version=3', '-cpu', 'cortex-a57', '-accel', 'tcg', '-smp', '2', '-m', '1024M',
       '-nodefaults', '-display', 'none', '-serial', 'stdio', '-monitor', 'none', '-no-reboot',
       '-kernel', str(W / 'emu/dl/linux'), '-initrd', str(W / 'emu/fw.cpio.gz'),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=7 panic=1',
       '-netdev', f'user,id=lab,restrict=on,net=192.168.76.0/24,host=192.168.76.2,dhcpstart={GUEST},hostfwd=tcp:127.0.0.1:{port}-{GUEST}:80',
       '-device', 'virtio-net-device,netdev=lab,mac=52:54:00:02:03:01',
       '-object', 'rng-random,filename=/dev/urandom,id=rng0', '-device', 'virtio-rng-device,rng=rng0',
       '-pidfile', str(W / 'emu/qemu.pid')]
console = O / 'console.log'
info = dict(start=now(), host_port=port, guest=GUEST, upload_image=str(IMG),
            upload_sha256=hashlib.sha256(IMG.read_bytes()).hexdigest(), upload_size=IMG.stat().st_size,
            reset=RESET, qemu=shlex.join(cmd), vm_pid=None)


def save(): (O / 'result.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n')


def curl(args, stem, timeout):
    h = O / (stem + '.headers'); b = O / (stem + '.body')
    c = ['curl', '-q', '--noproxy', '*', '--connect-timeout', '5', '--max-time', str(timeout), '-sS', '--http1.1',
         '-H', 'Connection: close', '-D', str(h), '-o', str(b), '-w', '%{http_code} %{size_download} %{time_total}'] + args
    (O / (stem + '.curl')).write_text(shlex.join(c) + '\n')
    t0 = now()
    try:
        p = sp.run(c, stdout=sp.PIPE, stderr=sp.PIPE, timeout=timeout + 20)
        rc, out, err = p.returncode, p.stdout.decode('latin1'), p.stderr.decode('latin1')
    except sp.TimeoutExpired:
        rc, out, err = 'timeout', '', ''
    body = b.read_bytes() if b.exists() else b''
    hdr = h.read_bytes() if h.exists() else b''
    return dict(time=t0, curl_exit=rc, curl_stats=out.strip(), curl_stderr=err.strip()[:300],
                status_line=hdr.split(b'\r\n')[0].decode('latin1') if hdr else None,
                body_bytes=len(body) if b.exists() else None, body_sha256=hashlib.sha256(body).hexdigest(),
                body_head=body[:200].decode('latin1'))


def flash_lines():
    return sorted(set(x.decode('latin1') for x in console.read_bytes().splitlines() if x.startswith(b'LAB-FLASH')))


vm = None
with console.open('wb') as f:
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=f, stderr=sp.STDOUT)
    info['vm_pid'] = vm.pid; save()
    reason = 'timeout waiting for READY'
    ready = False
    try:
        end = time.monotonic() + 330
        while vm.poll() is None and time.monotonic() < end:
            if b'LAB: READY' in console.read_bytes():
                ready = True; break
            time.sleep(0.5)
        if not ready and vm.poll() is not None:
            reason = 'qemu exited before READY'
        if ready:
            info['ready'] = now(); save()
            info['get_root'] = curl([base + '/'], 'get_root', 20)
            if MODE != 'none':
                info['upload_started'] = now(); save()
                info['upload'] = curl(['-F', f'file=@{IMG};type=application/octet-stream',
                                       base + f'/cgi-bin/sys_mamage?opcode=5&reset={RESET}'],
                                      'upload', 900)
                info['upload_finished'] = now(); save()
                # let the vendor update chain run up to the flash stage (ends with reboot -f -> QEMU exits)
                t_up = time.monotonic(); last = None
                while vm.poll() is None and time.monotonic() < t_up + 420:
                    fl = flash_lines()
                    if any('vendor ubiformat exit' in x for x in fl):
                        if last is None: last = time.monotonic()
                        if time.monotonic() - last > 30:
                            reason = 'flash stage observed'; break
                    else:
                        last = None
                    time.sleep(1)
                else:
                    reason = 'qemu exited after upload' if vm.poll() is not None else 'timeout after upload'
            else:
                time.sleep(10); reason = 'probe only'
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        info.update(end=now(), qemu_exit=vm.returncode, stop_reason=reason); save()
        info['flash_lines'] = flash_lines(); save()
print(json.dumps(info, ensure_ascii=False, indent=2))
