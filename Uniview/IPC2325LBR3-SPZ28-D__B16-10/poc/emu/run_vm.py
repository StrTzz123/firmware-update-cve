#!/usr/bin/env python3
"""Boot the B16-10 (Uniview IPC2325LBR3-SPZ28-D) userland full-system in QEMU and run the PoC.

usage: python3 -I run_vm.py <initramfs.cpio.gz> <out_dir> [timeout_s]

qemu-system-arm -M virt (TCG) + Debian armmp 6.1 kernel; the vendor rootfs is the
initramfs and rdinit (/lab/init) execs the firmware's own /sbin/init, so the vendor
rcS / init.sh boot the real userland. /lab/poc.sh (guest/poc.sh) then runs the vendor
updater on the original / tampered / forged packages. All output is on the serial
console, stored in <out_dir>/console.log. One VM at a time; the VM is always
terminated on exit.
"""
import datetime
import json
import shlex
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

args = [a for a in sys.argv[1:] if a != '--net']
net = '--net' in sys.argv[1:]          # guest -> lab HTTP server; run inside a loopback-only netns (netns_run.sh)
initrd, d = Path(args[0]).resolve(), Path(args[1]).resolve()
limit = int(args[2]) if len(args) > 2 else 300
slug = 'IPC2325LBR3-SPZ28-D__B16-10'
kernel = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
END = (b'=== B16-10 POC END', b'=== B16-10 FORGED-ROOTFS BOOT END')


def mine():
    return [s for s in sp.run(['pgrep', '-a', 'qemu-system'], capture_output=True, text=True
                               ).stdout.splitlines() if slug in s and 'run_vm' not in s]


if mine():
    raise SystemExit('a B16-10 VM is already running: %s' % mine())
d.mkdir(parents=True, exist_ok=True)
cmd = ['/usr/bin/qemu-system-arm', '-M', 'virt,highmem=off', '-cpu', 'cortex-a7', '-smp', '2',
       '-accel', 'tcg,thread=multi', '-m', '768M', '-nodefaults', '-display', 'none',
       '-monitor', 'none', '-no-reboot', '-kernel', str(kernel), '-initrd', str(initrd),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs panic=-1 loglevel=4',
       '-serial', 'stdio', '-pidfile', str(d / 'qemu.pid')]
if net:
    cmd += ['-netdev', 'user,id=lan,restrict=off,net=192.168.0.0/24,host=192.168.0.2,dhcpstart=192.168.0.15',
            '-device', 'virtio-net-device,netdev=lan,mac=52:54:00:16:10:01']
(d / 'argv.txt').write_text(shlex.join(cmd) + '\n')
info = {'start': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'pid': None}
console = d / 'console.log'


def on_signal(sig, frame):
    raise KeyboardInterrupt()


for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(s, on_signal)
with console.open('wb') as so, (d / 'qemu.stderr').open('wb') as se:
    p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=so, stderr=se, cwd=str(d))
    info['pid'] = p.pid
    print('qemu pid', p.pid, info['start'], flush=True)
    deadline = time.monotonic() + limit
    try:
        while time.monotonic() < deadline and p.poll() is None:
            time.sleep(1)
            raw = console.read_bytes()
            if any(e in raw for e in END):
                info['result'] = 'poc_end'
                try:
                    p.wait(timeout=40)
                except sp.TimeoutExpired:
                    pass
                break
            if b'Kernel panic' in raw:
                info['result'] = 'kernel_panic'
                break
        else:
            info['result'] = 'exited' if p.poll() is not None else 'timeout'
    except KeyboardInterrupt:
        info['result'] = 'interrupted'
    finally:
        if p.poll() is None:
            info['host_sent'] = 'SIGTERM'
            p.terminate()
            try:
                p.wait(timeout=10)
            except sp.TimeoutExpired:
                info['host_sent'] = 'SIGKILL'
                p.kill()
        info['qemu_exit'] = p.wait()
        info['end'] = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
        info['leftover'] = mine()
        (d / 'result.json').write_text(json.dumps(info, indent=1) + '\n')
        print(info, flush=True)
