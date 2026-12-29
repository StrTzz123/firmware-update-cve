#!/usr/bin/env python3
"""B02-08 PoC driver: boot the unmodified Venus OS v2.94 (vendor kernel + vendor /sbin/init,
A/B rootfs taken verbatim from the .swu) in QEMU with an attacker-controlled USB stick
attached, and record what the vendor init scripts do with it.

usage: poc_vm.py <_work dir> <output dir> [max_seconds]

One VM at a time. The VM is always terminated in finally. Serial 0 (kernel + init
messages) -> <out>/console.log, serial 1 (lab observer) -> <out>/guest.log.
"""
import json
import os
import shlex
import signal
import socket
import subprocess as sp
import sys
import time
from datetime import datetime
from pathlib import Path

W = Path(sys.argv[1])
O = Path(sys.argv[2])
MAX = int(sys.argv[3]) if len(sys.argv) > 3 else 240
O.mkdir(parents=True, exist_ok=True)
E = W / 'extract'


def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def log(*a):
    print(stamp(), *a, flush=True)


kernel = E / 'rootfs/boot/zImage-5.10.109-venus-8'
cmd = ['qemu-system-arm', '-M', 'orangepi-pc', '-m', '1024M', '-accel', 'tcg,thread=single',
       '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
       '-serial', 'file:' + str(O / 'guest.log'),
       '-no-reboot', '-pidfile', str(W / 'vm.pid'),
       '-kernel', str(kernel), '-dtb', str(W / 'h3-poc.dtb'),
       '-drive', f'file={E}/card.img,format=raw,if=sd,snapshot=on',
       '-drive', f'file={E}/usb.img,format=raw,if=none,id=usbstick,snapshot=on',
       '-device', 'usb-storage,bus=usb-bus.0,drive=usbstick',
       '-append', 'console=ttyS0,115200 earlycon=uart8250,mmio32,0x01c28000 '
                  'root=/dev/mmcblk1p2 ro rootwait rootfstype=ext4 loglevel=7 maxcpus=1 panic=-1',
       '-nic', 'user,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,mac=52:54:00:02:08:15']
(O / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')


def read(p):
    return p.read_bytes() if p.exists() else b''


def stop(sig, frame):
    raise SystemExit(128 + sig)


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGHUP, stop)
summary = {'start': stamp(), 'qemu_cmd': shlex.join(cmd), 'host_pid': os.getpid()}
for name in ['guest.log', 'console.log', 'qemu.stderr']:
    (O / name).write_bytes(b'')
t0 = time.monotonic()
reason = 'timeout'
with (O / 'console.log').open('wb') as console, (O / 'qemu.stderr').open('wb') as err:
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=console, stderr=err)
    log('pid', vm.pid)
    summary['pid'] = vm.pid
    try:
        while vm.poll() is None and time.monotonic() - t0 < MAX:
            time.sleep(1)
            con = read(O / 'console.log')
            guest = read(O / 'guest.log')
            sec = round(time.monotonic() - t0, 1)
            if b'Kernel panic' in con:
                reason = 'kernel panic'
                break
            if sec >= 70 and b'INIT: version' not in con:
                reason = 'did not reach init in 70s'
                break
            if b'=== END POC SUMMARY ===' in guest:
                reason = 'poc summary captured'
                time.sleep(3)
                break
    finally:
        if vm.poll() is None:
            log('terminating own VM', vm.pid)
            vm.terminate()
            try:
                vm.wait(timeout=10)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        summary.update(end=stamp(), reason=reason, qemu_exit=vm.returncode,
                       seconds=round(time.monotonic() - t0, 1))
        (O / 'result.json').write_text(json.dumps(summary, indent=2) + '\n')
        log('vm exit', vm.returncode, reason, summary['seconds'], 's')
