#!/usr/bin/env python3
"""Boot the Mini-4S guest once in qemu-system-arm (TCG) and run /lab/poc.sh over the serial console.

The guest runs the firmware's own initramfs rootfs and boot chain (/init -> /etc/inittab ->
/etc/init.d/rcS) on the generic Debian armmp kernel, because the vendor kernel (2.6.30 for the
Atmel AT91SAM9G45-EKES board) has no machine model in QEMU.  Only the loopback serial line is
used (no network).  Raw UART bytes go to <out>/console.log; the block between the PoC markers
goes to <out>/poc_output.txt.

usage: run_vm.py <kernel> <guest.cpio> <outdir>
"""
import sys, os, subprocess as sp, time, shlex, signal, selectors, datetime
from pathlib import Path

K, cpio, D = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
D.mkdir(parents=True, exist_ok=True)


def log(s):
    with (D / 'events.log').open('a') as f:
        print(datetime.datetime.now().astimezone().isoformat(), s, file=f)


def interrupted(sig, frame):
    raise SystemExit(128 + sig)


for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig, interrupted)

argv = ['qemu-system-arm', '-name', 'B04-16-Mini-4S-poc', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-accel', 'tcg', '-m', '1024',
        '-nodefaults', '-display', 'none', '-no-reboot', '-monitor', 'none', '-serial', 'stdio',
        '-kernel', str(K), '-initrd', str(cpio), '-append', 'console=ttyAMA0,115200 rdinit=/init loglevel=4 panic=-1']
(D / 'qemu.argv').write_text(shlex.join(argv) + '\n')
(D / 'events.log').write_bytes(b'')
raw = bytearray()
sel = selectors.DefaultSelector()


def until(marker, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if marker and marker in raw:
            return True
        if sel.select(0.15):
            data = os.read(vm.stdout.fileno(), 65536)
            if not data:
                break
            console.write(data)
            raw.extend(data)
        elif vm.poll() is not None:
            break
    return False


def send(line):
    log('UART input ' + repr(line))
    vm.stdin.write((line + '\n').encode())
    vm.stdin.flush()


rc = 1
with (D / 'console.log').open('wb', buffering=0) as console, (D / 'qemu.stderr').open('wb') as err:
    vm = sp.Popen(argv, stdin=sp.PIPE, stdout=sp.PIPE, stderr=err)
    try:
        sel.register(vm.stdout, selectors.EVENT_READ)
        log('pid=%d' % vm.pid)
        t0 = time.monotonic()
        ok = until(b'activate this console', 90)          # vendor inittab: ::askfirst:/bin/sh
        log('askfirst prompt %s after %.1fs' % ('observed' if ok else 'NOT observed', time.monotonic() - t0))
        send('')
        until(None, 1.5)
        send('sh /lab/poc.sh')
        ok2 = until(b'__POC_END__', 240)
        log('PoC end marker %s after %.1fs' % ('observed' if ok2 else 'NOT observed', time.monotonic() - t0))
        until(None, 1.0)
        rc = 0 if (ok and ok2) else 2
        send('sync; poweroff -f')
        if not until(None, 3) and vm.poll() is None:
            pass
        try:
            vm.wait(timeout=25)
        except sp.TimeoutExpired:
            log('guest did not power off; terminating QEMU')
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
        log('qemu exit=%d' % vm.returncode)
if b'__POC_BEGIN__' in raw and b'__POC_END__' in raw:
    i = raw.index(b'__POC_BEGIN__') + len(b'__POC_BEGIN__')
    j = raw.index(b'__POC_END__', i)
    (D / 'poc_output.txt').write_bytes(raw[i:j])
print((D / 'events.log').read_text(), end='')
print('rc=%d console bytes=%d' % (rc, len(raw)))
sys.exit(rc)
