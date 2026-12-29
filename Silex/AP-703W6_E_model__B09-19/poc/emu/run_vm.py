"""Launch the QEMU-virt lab VM for the Silex AP-703W6 E model PoC (one VM at a time).

Derived from the verified pass5 launcher of the Codex emulation pass
(report_dir/emulation_evidence/run-vm.py).  Differences: 1024 MiB RAM (the initramfs carries two
31 MB test images), a second host forwarding for a guest-side TCP 5555 service (not used by the
current driver; kept for ad-hoc debugging), and a different VM name so that only this VM is
matched by clean-up checks.

usage: python3 run_vm.py <workdir> <out_dir> <limit_seconds>
  <workdir> holds debian/linux and guest.cpio (build_vm.sh).  The VM is stopped when
  <workdir>/stop appears, when the guest exits/reboots (-no-reboot) or after <limit_seconds>.
  Ports are written to <out_dir>/host_port (HTTP) and <out_dir>/op_port (operator channel).
"""
import shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path

work, out, limit = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
for stale in ('stop', 'vm.pid'):
    (work / stale).unlink(missing_ok=True)
name = 'B09-19-poc'


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


hp, op = free_port(), free_port()
cmd = ['qemu-system-aarch64', '-name', name, '-M', 'virt', '-cpu', 'cortex-a53', '-accel', 'tcg',
       '-m', '1024M', '-smp', '2', '-display', 'none', '-monitor', 'none', '-nodefaults', '-no-reboot',
       '-kernel', str(work / 'debian/linux'), '-initrd', str(work / 'guest.cpio'),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 panic=-1 loglevel=7',
       '-serial', 'file:' + str(out / 'console.log'),
       '-chardev', 'file,id=diag,path=' + str(out / 'guest.log'),
       '-device', 'virtio-serial-device', '-device', 'virtserialport,chardev=diag,name=lab.diag',
       '-device', 'virtio-rng-device',
       '-netdev', f'user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24,'
                  f'hostfwd=tcp:127.0.0.1:{hp}-10.0.2.15:80,hostfwd=tcp:127.0.0.1:{op}-10.0.2.15:5555',
       '-device', 'virtio-net-device,netdev=lan,mac=52:54:00:09:19:01',
       '-pidfile', str(work / 'vm.pid')]
idx = cmd.index('-netdev')
cmd[idx:idx] = ['-netdev', 'hubport,id=other,hubid=19',
                '-device', 'virtio-net-device,netdev=other,mac=52:54:00:09:19:02']


def stop(*args):
    raise SystemExit(128 + args[0])


for sg in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(sg, stop)
(out / 'cmd.txt').write_text(shlex.join(cmd) + '\n')
(out / 'host_port').write_text(f'{hp}\n')
(out / 'op_port').write_text(f'{op}\n')
with (out / 'qemu.log').open('wb') as err, (out / 'run.log').open('w', buffering=1) as log:
    def note(*args):
        print(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), *args, file=log)

    vm = sp.Popen(cmd, stdout=err, stderr=err, stdin=sp.DEVNULL)
    try:
        note('start', name, 'pid', vm.pid, 'http_port', hp, 'op_port', op)
        start = time.monotonic()
        while time.monotonic() - start < limit and vm.poll() is None:
            if (work / 'stop').exists():
                break
            time.sleep(1)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(8)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        note('reaped', vm.pid, 'exit', vm.wait())
