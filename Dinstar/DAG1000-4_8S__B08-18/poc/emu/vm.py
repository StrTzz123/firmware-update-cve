#!/usr/bin/env python3
"""vm.py — one transient ARM virt guest for the B08-18 lab (full-system QEMU).

  vm.py start <lab_dir> <tools_dir> <run_dir>   build initramfs from <lab>/_work/rootfs, boot
  vm.py stop  <run_dir>                          terminate this VM (pid from vm.json) and verify
  vm.py ctl   <run_dir> <command> [--wait N]     run <command> in the guest (lab shell, TCP 5555)
  vm.py tail  <run_dir> [N]                      last N lines of the guest console

Same machine as the Codex pass (qemu-system-arm -M virt, TCG, Debian 6.1.0-50-armmp kernel), plus:
  * three virtio-blk disks (one per flash partition) keeping /flash, /backup, /userfs across reboots;
  * no -no-reboot, so the vendor scripts' own `reboot -f` really reboots the device;
  * guest TCP 5555 (lab-only `nc -ll -e /bin/sh`) forwarded to 127.0.0.1 as operator channel.
Only 127.0.0.1 loopback forwards; slirp restrict=on (no network from the guest).
"""
import json, os, shutil, signal, socket, subprocess as sp, sys, time, pathlib

HOME = pathlib.Path.home()
KERNEL = HOME / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def start(lab, tools, run):
    lab, tools, run = map(pathlib.Path, (lab, tools, run))
    rootfs = lab / '_work/rootfs'
    run_ = lab / '_work/run'
    disks = {'flash': 256, 'backup': 192, 'userfs': 128}   # MiB, one filesystem per flash partition
    for name, mib in disks.items():
        d = run_ / ('lab_%s.raw' % name)
        if not d.exists():
            with open(d, 'wb') as f:
                f.truncate(mib << 20)
            sp.check_call(['mkfs.ext4', '-q', '-F', '-b', '4096', '-O', '^metadata_csum_seed,^orphan_file',
                           '-L', 'lab' + name, str(d)])
    assert rootfs.is_dir() and KERNEL.is_file()
    (rootfs / 'lab/skip_vendor').unlink(missing_ok=True)
    if os.environ.get('LAB_SKIP_VENDOR') == '1':
        (rootfs / 'lab/skip_vendor').touch()
    run.mkdir(parents=True, exist_ok=True)
    for d in ('etc', 'proc', 'sys', 'dev', 'tmp', 'run', 'mnt/data'):
        (rootfs / d).mkdir(parents=True, exist_ok=True)
    (rootfs / 'lab/init.sh').write_bytes((tools / 'guest-init.sh').read_bytes())
    os.chmod(rootfs / 'lab/init.sh', 0o755)
    names = sorted(p.relative_to(rootfs).as_posix() for p in rootfs.rglob('*'))
    cpio_input = '\0'.join(names) + '\0'
    env = dict(os.environ, PATH=str(HOME / '.conda/envs/iotverify/bin') + ':' + os.environ['PATH'])
    with (lab / '_work/boot.cpio.gz').open('wb') as out:
        sp.run('set -o pipefail; cpio -o --quiet -0 --owner=0:0 -H newc | gzip -1', shell=True, cwd=rootfs, env=env,
               input=cpio_input.encode(), stdout=out, check=True, executable='/bin/bash')
    assert (lab / '_work/boot.cpio.gz').stat().st_size > 1_000_000, 'initramfs build failed'
    p80, p443, pctl = free_port(), free_port(), free_port()
    while len({p80, p443, pctl}) != 3:
        p80, p443, pctl = free_port(), free_port(), free_port()
    cmd = ['qemu-system-arm', '-name', 'B08-18-poc', '-M', 'virt,highmem=off', '-cpu', 'max',
           '-m', '768M', '-smp', '2', '-accel', 'tcg', '-nodefaults', '-display', 'none',
           '-monitor', 'none', '-serial', 'file:' + str(run / 'console.log'),
           '-pidfile', str(run / 'qemu.pid'), '-kernel', str(KERNEL), '-initrd', str(lab / '_work/boot.cpio.gz'),
           '-append', 'console=ttyAMA0,115200 rdinit=/lab/init.sh loglevel=4 panic=-1 net.ifnames=0',
           '-netdev', 'user,id=n,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dns=192.168.0.3,'
                      'hostfwd=tcp:127.0.0.1:%d-192.168.0.1:80,hostfwd=tcp:127.0.0.1:%d-192.168.0.1:443,'
                      'hostfwd=tcp:127.0.0.1:%d-192.168.0.1:5555' % (p80, p443, pctl),
           '-device', 'virtio-net-device,netdev=n,mac=52:54:00:08:18:01',
           '-drive', 'file=%s,format=raw,if=none,id=disk0' % (run_ / 'lab_flash.raw'),
           '-device', 'virtio-blk-device,drive=disk0',
           '-drive', 'file=%s,format=raw,if=none,id=disk1' % (run_ / 'lab_backup.raw'),
           '-device', 'virtio-blk-device,drive=disk1',
           '-drive', 'file=%s,format=raw,if=none,id=disk2' % (run_ / 'lab_userfs.raw'),
           '-device', 'virtio-blk-device,drive=disk2',
           '-object', 'rng-random,filename=/dev/urandom,id=r0', '-device', 'virtio-rng-device,rng=r0']
    log = open(run / 'vm.log', 'a')
    log.write(time.strftime('%FT%T%z ') + ' '.join(cmd) + '\n')
    log.flush()
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=log, stderr=log, cwd=run, start_new_session=True)
    info = {'pid': vm.pid, 'port80': p80, 'port443': p443, 'portctl': pctl, 'started': time.strftime('%FT%T%z'),
            'qemu': ' '.join(cmd)}
    (run / 'vm.json').write_text(json.dumps(info, indent=1))
    time.sleep(1.5)
    print(json.dumps({k: v for k, v in info.items() if k != 'qemu'}))


def stop(run):
    run = pathlib.Path(run)
    info = json.loads((run / 'vm.json').read_text())
    pid = info['pid']
    try:
        cmd = open('/proc/%d/cmdline' % pid, 'rb').read()
    except FileNotFoundError:
        print('VM already gone (pid %d)' % pid)
        return
    assert b'B08-18-poc' in cmd and str(run).encode() in cmd, 'pid %d is not this lab VM' % pid
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        if not os.path.exists('/proc/%d' % pid):
            break
        time.sleep(0.5)
    else:
        os.kill(pid, signal.SIGKILL)
        time.sleep(1)
    print('VM pid %d stopped; alive=%s' % (pid, os.path.exists('/proc/%d' % pid)))


def ctl(run, command, wait=60):
    run = pathlib.Path(run)
    info = json.loads((run / 'vm.json').read_text())
    tag = 'B08MARK%d' % int(time.time() * 1000)
    s = socket.create_connection(('127.0.0.1', info['portctl']), timeout=5)
    s.settimeout(wait)
    s.sendall(('%s; echo "%s rc=$?"\n' % (command, tag)).encode())
    buf = b''
    while True:
        try:
            chunk = s.recv(65536)
        except socket.timeout:
            buf += ('[ctl: timeout after %ds]' % wait).encode()
            break
        if not chunk:
            break
        buf += chunk
        if (tag + ' rc=').encode() in buf:
            break
    s.close()
    out = buf.decode('latin1').replace('\r\n', '\n')
    print(out.rstrip('\n'))
    return out


def tail(run, n=40):
    data = pathlib.Path(run, 'console.log').read_bytes().replace(b'\r', b'')
    lines = data.decode('latin1').split('\n')
    print('\n'.join(lines[-int(n):]))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'start':
        start(*a[1:4])
    elif a[0] == 'stop':
        stop(a[1])
    elif a[0] == 'ctl':
        wait = 60
        if '--wait' in a:
            i = a.index('--wait'); wait = int(a[i + 1]); a = a[:i]
        ctl(a[1], a[2], wait)
    elif a[0] == 'tail':
        tail(a[1], a[2] if len(a) > 2 else 40)
