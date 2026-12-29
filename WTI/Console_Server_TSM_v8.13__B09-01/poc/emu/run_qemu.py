#!/usr/bin/env python3
"""B09-01 lab: boot the vendor rootfs in full-system QEMU (ARM virt, TCG) and stop when the
guest PoC stage prints "=== DONE ===".  One VM per run; the VM is always terminated.

Usage: python3 -I run_qemu.py <workdir> <out_dir> [limit_seconds]
  <workdir>/boot.cpio  initramfs built by build_initramfs.py
  <out_dir>/qemu.cmd, console.log (ttyAMA0), guest.log (virtio console with the lab output),
            run.json, qemu.log
Machine setup is the Codex "uart" configuration: substitute kernel vmlinuz-6.1.0-50-armmp,
Cortex-A15, PCI bridge with 5 null pci-serial ports, MMIO/GPIO placeholder, user-mode network.
"""
import datetime, fcntl, json, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path

W, O = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 420
O.mkdir(parents=True, exist_ok=False)
lock = (W / 'vm.lock').open('w')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
K = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
GUEST = '192.168.168.168'  # the vendor /bin/server configures eth0 with this address
cmd = ['qemu-system-arm', '-name', 'B09-01-lab', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '1024M', '-smp', '2',
       '-accel', 'tcg', '-display', 'none', '-monitor', 'none', '-nodefaults', '-no-reboot',
       '-kernel', str(K), '-initrd', str(W / 'boot.cpio'),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 panic=-1 loglevel=7',
       '-serial', 'file:' + str(O / 'console.log'), '-chardev', 'file,id=diag,path=' + str(O / 'guest.log'),
       '-device', 'virtio-serial-device', '-device', 'virtconsole,chardev=diag', '-device', 'virtio-rng-device',
       '-netdev', 'hubport,id=other,hubid=1', '-device', 'virtio-net-device,netdev=other,mac=52:54:00:09:01:02',
       '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=192.168.168.0/24,host=192.168.168.2,dhcpstart=' + GUEST,
       '-device', 'virtio-net-device,netdev=lan,mac=52:54:00:09:01:01',
       '-pidfile', str(W / 'qemu.pid'),
       '-device', 'pci-bridge,id=labpci,chassis_nr=1']
for i in range(5):
    cmd += ['-chardev', 'null,id=tty%d' % i, '-device', 'pci-serial,chardev=tty%d,bus=labpci,addr=%d' % (i, i + 1)]
(O / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


info = {'start_utc': now(), 'stop_reason': 'time limit'}
def flush():
    (O / 'run.json').write_text(json.dumps(info, indent=2) + '\n')


def stop(signo, frame):
    raise InterruptedError(signo)


for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(sig, stop)
with (O / 'qemu.log').open('wb') as log:
    p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT)
    try:
        info['pid'] = p.pid
        flush()
        start = time.monotonic()
        while time.monotonic() - start < LIMIT:
            if p.poll() is not None:
                info['stop_reason'] = 'QEMU exited'
                break
            buf = b''.join(f.read_bytes() for f in (O / 'guest.log', O / 'console.log') if f.exists())
            if b'=== DONE ===' in buf:
                info['stop_reason'] = 'lab poc finished'
                time.sleep(2)
                break
            time.sleep(1)
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=10)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        info.update(qemu_exit=p.wait(), end_utc=now(), seconds=round(time.monotonic() - start, 1))
        flush()
print((O / 'run.json').read_text())
