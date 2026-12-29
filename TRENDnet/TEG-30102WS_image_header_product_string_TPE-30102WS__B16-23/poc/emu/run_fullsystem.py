#!/usr/bin/env python3
"""Boot the TRENDnet TEG-30102WS (B16-23) userland in full-system QEMU (Malta,
Debian vmlinux-4.19.0-21-4kc-malta + vendor rootfs as initramfs, vendor
/sbin/init and /etc/init.d/rcS unmodified) and run the PoC hook inside the
guest.  The serial console is captured verbatim to <out>.console.log.

usage: python -I run_fullsystem.py <initramfs.cpio.gz> <outprefix> [--timeout 240]
"""
import os, selectors, signal, subprocess, sys, time

initrd, out = sys.argv[1], sys.argv[2]
timeout = int(sys.argv[sys.argv.index('--timeout') + 1]) if '--timeout' in sys.argv else 240
K = os.path.expanduser('~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta')
argv = ['qemu-system-mipsel', '-name', 'B16-23-poc', '-M', 'malta', '-cpu', '24Kf', '-m', '768', '-accel', 'tcg',
        '-display', 'none', '-monitor', 'none', '-serial', 'stdio', '-no-reboot', '-nic', 'none',
        '-kernel', K, '-initrd', initrd,
        '-append', 'console=ttyS0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=2']
stop = False


def on_term(signum, frame):
    raise InterruptedError('signal %d' % signum)


signal.signal(signal.SIGTERM, on_term)
signal.signal(signal.SIGHUP, on_term)
t0 = time.time()
with open(out + '.console.log', 'wb', buffering=0) as log, open(out + '.cmd.txt', 'w') as cmd:
    cmd.write('$ ' + ' '.join(argv) + '\n')
    vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    try:
        sel = selectors.DefaultSelector()
        sel.register(vm.stdout, selectors.EVENT_READ)
        buf = b''
        state = None
        while time.time() - t0 < timeout:
            if not sel.select(timeout=0.5):
                if vm.poll() is not None:
                    break
                continue
            chunk = os.read(vm.stdout.fileno(), 65536)
            if not chunk:
                break
            log.write(chunk)
            buf = (buf + chunk)[-8192:]
            if state is None and b'=== B16-23 PoC: start ===' in buf:
                state = 'started'
            if b'=== B16-23 PoC: done ===' in buf:
                state = 'done'
                time.sleep(3)          # let trailing console output drain
                break
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill(); vm.wait()
        log.write(vm.stdout.read())
rc = vm.wait()
left = subprocess.run(['sh', '-c', 'pgrep -a qemu-system | grep -c "B16-23-poc" || true'], capture_output=True, text=True).stdout.strip()
print('qemu pid=%d rc=%d elapsed=%.0fs state=%s leftover B16-23-poc VMs=%s console=%s.console.log' % (
    vm.pid, rc, time.time() - t0, state, left, out))
