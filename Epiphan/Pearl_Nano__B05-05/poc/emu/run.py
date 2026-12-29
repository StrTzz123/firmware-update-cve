#!/usr/bin/env python3
"""Boot the emulated Pearl Nano once and capture what the vendor updater does with the crafted packages.

Same machine setup as emulation_evidence (QEMU xlnx-zcu102, vendor ARM64 kernel from image.ub, device tree
reduced to the nodes QEMU implements, SD card built by build.py). The only guest-side change is an extra
initramfs (newc cpio) that overwrites /init of the vendor built-in initramfs with a copy that
  * copies guest-poc.sh into the overlay root before switch_root, and
  * adds one inittab line '::sysinit:/bin/sh /b05-poc.sh' right after '::sysinit:/etc/rc.sysinit'.
No vendor binary, script, web program or configuration is modified.

UART0 (console) -> <out>/console.log, UART1 -> <out>/guest.log. The guest hook writes its transcript to
/tmp/b05-poc.log first and copies it to both UARTs (UART1 incrementally, the console once at the end).
usage: run.py <out dir>      environment: B05_WORK (scratch dir holding Image, qemu.dtb, sd.img, builtin.cpio)
"""
from pathlib import Path
import datetime
import difflib
import os
import shlex
import signal
import socket
import subprocess as sp
import sys
import time

W = Path(os.environ.get('B05_WORK', '_work'))
O = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('out')
HERE = Path(__file__).resolve().parent
O.mkdir(parents=True, exist_ok=True)
LIMIT = float(os.environ.get('B05_LIMIT', '420'))      # seconds until the VM is stopped
NAME = 'B05-05-poc'


def cpio_get(blob, want):
    pos = 0
    while pos + 110 <= len(blob):
        if blob[pos:pos + 6] != b'070701':
            raise ValueError('bad cpio magic at %d' % pos)
        f = [int(blob[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        size, namesize = f[6], f[11]
        name = blob[pos + 110:pos + 110 + namesize - 1].decode()
        dpos = pos + 110 + namesize
        dpos += -dpos % 4
        if name == want:
            return blob[dpos:dpos + size]
        if name == 'TRAILER!!!':
            break
        pos = dpos + size
        pos += -pos % 4
    raise KeyError(want)


def newc(entries):
    out = bytearray()
    for ino, (name, mode, data) in enumerate(entries, 100):
        nb = name.encode() + b'\0'
        fields = [ino, 0o100000 | mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(nb), 0]      # S_IFREG | mode
        blob = b'070701' + b''.join(b'%08X' % x for x in fields) + nb
        out += blob + b'\0' * (-len(blob) % 4)
        out += data + b'\0' * (-len(data) % 4)
    nb = b'TRAILER!!!\0'
    blob = b'070701' + b''.join(b'%08X' % x for x in [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(nb), 0]) + nb
    out += blob + b'\0' * (-len(blob) % 4)
    out += b'\0' * (-len(out) % 512)
    return bytes(out)


# --- instrumented initramfs ------------------------------------------------------------------------------
original = cpio_get((W / 'builtin.cpio').read_bytes(), 'init').decode()
marker = '    echo "Switching from boot root file system to the real thing"'
assert original.count(marker) == 1
extra = '''    echo "b05: instrumented init active, invoked as $0, ROOT=$ROOT, hook: $(ls -l /b05-poc.sh 2>&1)" > /dev/console
    cat /b05-poc.sh > "$ROOT/b05-poc.sh"
    while IFS= read -r line; do
        echo "$line"
        if [ "$line" = "::sysinit:/etc/rc.sysinit" ]; then echo "::sysinit:/bin/sh /b05-poc.sh"; fi
    done < "$ROOT/etc/inittab" > "$ROOT/etc/inittab.b05"
    mv "$ROOT/etc/inittab.b05" "$ROOT/etc/inittab"
'''
(O / 'init.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True), original.replace(marker, extra + marker).splitlines(True),
                                                         'original/init', 'instrumented/init')))
hook = (HERE / 'guest-poc.sh').read_text().replace('\r\n', '\n').encode()
patched_init = original.replace(marker, extra + marker).encode()
(W / 'poc.cpio').write_bytes(newc([('init', 0o755, patched_init), ('b05-poc.sh', 0o755, hook)]))

# --- QEMU ------------------------------------------------------------------------------------------------
with socket.socket() as s:
    try:
        s.bind(('127.0.0.1', 45115))
    except OSError:
        s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
cmd = ['qemu-system-aarch64', '-name', NAME, '-M', 'xlnx-zcu102', '-accel', 'tcg', '-smp', '4', '-m', '2048',
       '-display', 'none', '-audio', 'none', '-monitor', 'none',
       '-serial', 'file:' + str(O / 'console.log'), '-serial', 'file:' + str(O / 'guest.log'),
       '-no-reboot', '-kernel', str(W / 'Image'), '-dtb', str(W / 'qemu.dtb'),
       '-drive', 'file=%s,format=raw,if=sd,index=0,snapshot=on' % (W / 'sd.img'),
       '-append', 'earlycon=cdns,mmio,0xff000000,115200n8 console=ttyPS0,115200 clk_ignore_unused cma=1150m '
                  'strict-devmem=0 BOOTDEV=/dev/mmcblk0p1 ROOTDEV=/dev/mmcblk0p2 loglevel=7 panic=-1',
       '-initrd', str(W / 'poc.cpio'),
       '-nic', 'user,model=cadence_gem,mac=52:54:00:05:05:05,restrict=on,ipv6=off,'
               'hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80' % port]
(O / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')


def stop(sig, frame):
    raise KeyboardInterrupt


for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, stop)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def http_root():
    c = ['curl', '-q', '--noproxy', '*', '--connect-timeout', '3', '--max-time', '8', '--http1.1', '-sS', '--raw', '-i',
         'http://127.0.0.1:%d/' % port]
    r = sp.run(c, stdout=sp.PIPE, stderr=sp.PIPE)
    if r.stdout.startswith(b'HTTP/'):
        (O / 'http-root.raw').write_bytes(r.stdout)
        (O / 'http-root.cmd').write_text(shlex.join(c) + '\n')
        return r.stdout.split(b'\r\n', 1)[0].decode()
    return None


summary = {'started': now(), 'qemu_name': NAME, 'host_port': port, 'probes': []}
t0 = time.monotonic()
with (O / 'qemu.log').open('wb') as err:
    p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=err)
    summary['pid'] = p.pid
    try:
        last_probe = -100
        done_at = None
        http_ok = False
        while time.monotonic() - t0 < LIMIT and p.poll() is None:
            time.sleep(1)
            el = time.monotonic() - t0
            # the hook copies its transcript to both UARTs (see guest-poc.sh)
            data = (O / 'guest.log').read_bytes() + (O / 'console.log').read_bytes()
            if done_at is None and b'@@POC-END' in data:
                done_at = el
                summary['poc_end_after_s'] = round(el, 1)
                last_probe = -100
            if el - last_probe >= 15 and (done_at is not None or el > 60):
                last_probe = el
                st = http_root()
                summary['probes'].append({'time': now(), 'elapsed_s': round(el, 1), 'status': st})
                http_ok = bool(st)
            # keep the VM for a while after the PoC so that the web server can be probed too
            if done_at is not None and (http_ok or el - done_at > 100):
                break
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=10)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        summary.update(ended=now(), qemu_exit=p.returncode, elapsed_s=round(time.monotonic() - t0, 2))
(O / 'run.json').write_text(__import__('json').dumps(summary, indent=2) + '\n')
print(__import__('json').dumps(summary, indent=2))
