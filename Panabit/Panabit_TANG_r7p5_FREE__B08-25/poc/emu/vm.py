#!/usr/bin/env python3
"""B08-25 Panabit lab VM launcher (one guest at a time).

usage: vm.py <lab_work_dir> install|run <run_name>
  install : boots the vendor ISO kernel + vendor initrd + lab hook, runs the vendor /sbin/xinstall
            onto the 8 GiB sparse disk <lab_work_dir>/panabit.raw (defaults accepted).
  run     : boots the installed disk through its own GRUB (vendor boot path, nothing injected).
Start it inside the isolated network namespace (ns_run.sh). The management slirp is the only
NIC connected to the host side and has no `restrict=on`, so the guest can reach the fake cloud on
the namespace loopback (guest address 192.168.0.1 = slirp host alias = 127.0.0.1 in the namespace).
Outside the namespace this launcher would give the guest real network access - do not run it there.
"""
import datetime
import re
import subprocess as sp
import sys
import time
from pathlib import Path

work = Path(sys.argv[1]).resolve()
mode, run = sys.argv[2], sys.argv[3]
assert mode in ('install', 'run') and re.fullmatch('[A-Za-z0-9-]+', run)
dest = work / 'runs' / run
dest.mkdir(parents=True, exist_ok=True)
disk = work / 'panabit.raw'
pidfile = work / 'qemu.pid'
if pidfile.exists():
    raise SystemExit('existing QEMU pid file %s - check before proceeding' % pidfile)
if mode == 'install':
    with disk.open('xb') as f:
        f.truncate(8 * 1024 ** 3)


def log(*a):
    line = ' '.join([datetime.datetime.now(datetime.timezone.utc).isoformat(), *map(str, a)])
    with (dest / 'events.log').open('a') as f:
        print(line, file=f)
    print(line, flush=True)


def build(accel):
    args = ['qemu-system-x86_64', '-name', 'B08-25-poc', '-machine', 'q35', '-accel', accel,
            '-cpu', 'host' if accel == 'kvm' else 'max',
            '-smp', '4,sockets=1,cores=4,threads=1', '-m', '4096M', '-nodefaults', '-display', 'none',
            '-vga', 'std', '-no-reboot', '-monitor', 'none', '-pidfile', str(pidfile),
            '-serial', 'stdio', '-serial', 'file:' + str(dest / 'ttyS1.log'),
            '-serial', 'file:' + str(dest / 'ttyS2.log'),
            '-drive', 'file=%s,if=none,id=os,format=raw' % disk,
            '-device', 'ide-hd,drive=os,bus=ide.0,bootindex=1,serial=B0825VIRTUAL',
            '-device', 'virtio-rng-pci']
    if mode == 'install':
        args += ['-kernel', str(work / 'iso/kernel/vmlinuz-5.4.119'), '-initrd', str(work / 'lab-initrd.img'),
                 '-append', 'waitusb=10 udev.children-max=1 rd.udev.children-max=1 net.ifnames=0 console=tty0 '
                            'console=ttyS0,9600n8 loglevel=7 panic=-1']
    mgmt = 'user,id=mgmt,ipv6=off,net=192.168.0.0/24,host=192.168.0.1,dhcpstart=192.168.0.200'
    args += ['-netdev', mgmt, '-device', 'e1000e,netdev=mgmt,mac=52:54:00:08:25:01,addr=03.0',
             '-netdev', 'hubport,id=data0,hubid=25', '-device', 'igb,netdev=data0,mac=52:54:00:08:25:02,addr=04.0']
    return args


def stop(signum, frame):
    raise SystemExit(f'signal {signum}')


for n in (1, 15):  # SIGHUP, SIGTERM
    import signal
    signal.signal(n, stop)

accel = 'kvm'
rc = None
while True:
    args = build(accel)
    (dest / 'qemu.cmd').write_text(' '.join(sp.list2cmdline([a]) for a in args) + '\n')
    steps = [('This installation will delete', b'\t\r'), ('Which disk', b'\r'), ('We will format disk', b'\t\r'),
             ('Which NIC', b'\r'), ('MGT PORT:', b'\r')] if mode == 'install' else []
    t0 = time.monotonic()
    console = dest / 'console.log'
    with console.open('wb') as out, (dest / 'qemu.stderr').open('wb') as err:
        proc = sp.Popen(args, stdin=sp.PIPE, stdout=out, stderr=err)
        try:
            log('QEMU started', proc.pid, mode, accel)
            offset = 0

            def send(data):
                log('ttyS0 input', repr(data))
                proc.stdin.write(data)
                proc.stdin.flush()

            while proc.poll() is None and time.monotonic() - t0 < 1500:
                time.sleep(.25)
                if (dest / 'stop').exists():
                    break
                if steps:
                    raw = console.read_bytes()[offset:]
                    plain = re.sub(rb'\x1b\[[0-9;?]*[ -/]*[@-~]', b'', raw)
                    if steps[0][0].encode() in plain:
                        label, keys = steps.pop(0)
                        log('installer prompt:', label)
                        time.sleep(.7)
                        offset = console.stat().st_size
                        send(keys)
            if proc.poll() is None:
                log('stop requested' if (dest / 'stop').exists() else 'time limit')
            else:
                log('QEMU exited', proc.returncode)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            rc = proc.returncode
            log('reaped', proc.pid, 'exit', rc)
            if pidfile.is_file() and pidfile.read_text().strip() == str(proc.pid):
                pidfile.unlink()
    if accel == 'kvm' and rc not in (0, None) and time.monotonic() - t0 < 10 and b'kvm' in (dest / 'qemu.stderr').read_bytes().lower():
        log('KVM not usable in this namespace, falling back to TCG')
        accel = 'tcg'
        continue
    break
sys.exit(rc or 0)
