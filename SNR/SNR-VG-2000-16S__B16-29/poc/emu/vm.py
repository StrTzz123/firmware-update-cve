#!/usr/bin/env python3
"""vm.py — one transient ARM virt guest for the B16-29 lab (full-system QEMU).

  vm.py start <lab_dir> <poc_dir> <run_dir>    build the initramfs from <lab>/_work/guest, boot
  vm.py stop  <run_dir>                         terminate this VM (pid from vm.json) and verify
  vm.py ctl   <run_dir> <command> [--wait N]    run <command> in the guest (lab shell, TCP 5555)
  vm.py tail  <run_dir> [N]                     last N lines of the guest console

Machine as in the Codex pass (qemu-system-arm -M virt, TCG, Debian 6.1.0-50-armmp kernel, GPIO
SPI device tree), plus:
  * three virtio-blk disks keeping /flash, /backup and /userfs across reboots;
  * no -no-reboot, so the vendor scripts' own `reboot -f` really reboots the device;
  * guest TCP 5555 (lab-only `nc -ll -e /bin/sh`) forwarded to 127.0.0.1 as operator channel.
Only 127.0.0.1 loopback forwards; slirp restrict=on (no outbound network from the guest).
"""
import json, os, signal, socket, subprocess as sp, sys, time, pathlib

HOME = pathlib.Path.home()
KERNEL = HOME / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
NAME = 'B16-29-poc'


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def start(lab, poc, run):
    lab, poc, run = [pathlib.Path(x).resolve() for x in (lab, poc, run)]   # QEMU starts with cwd=run
    rootfs = lab / '_work/guest'
    work = lab / '_work'
    run.mkdir(parents=True, exist_ok=True)
    disks = {'flash': 96, 'backup': 96, 'userfs': 64}   # MiB, one filesystem per flash partition
    for name, mib in disks.items():
        d = run / ('lab_%s.raw' % name)
        if not d.exists():
            with open(d, 'wb') as f:
                f.truncate(mib << 20)
            sp.check_call(['mkfs.ext4', '-q', '-F', '-b', '4096', '-O', '^metadata_csum_seed,^orphan_file',
                           '-L', 'lab' + name, str(d)])
    assert rootfs.is_dir() and KERNEL.is_file() and (work / 'spi.dtb').is_file()
    run.mkdir(parents=True, exist_ok=True)
    names = sorted(p.relative_to(rootfs).as_posix() for p in rootfs.rglob('*'))
    cpio_input = '\0'.join(names) + '\0'
    env = dict(os.environ, PATH=str(HOME / '.conda/envs/iotverify/bin') + ':' + os.environ['PATH'])
    with (work / 'guest.cpio.gz').open('wb') as out:
        sp.run('set -o pipefail; cpio -o --quiet -0 --owner=0:0 -H newc | gzip -1', shell=True, cwd=rootfs, env=env,
               input=cpio_input.encode(), stdout=out, check=True, executable='/bin/bash')
    assert (work / 'guest.cpio.gz').stat().st_size > 1_000_000, 'initramfs build failed'
    p80, pctl = free_port(), free_port()
    while p80 == pctl:
        p80, pctl = free_port(), free_port()
    cmd = ['qemu-system-arm', '-name', NAME, '-machine', 'virt,highmem=off', '-accel', 'tcg', '-cpu', 'max',
           '-m', '768M', '-smp', '2', '-nodefaults', '-display', 'none', '-monitor', 'none',
           '-serial', 'file:' + str(run / 'console.log'), '-pidfile', str(run / 'qemu.pid'),
           '-kernel', str(KERNEL), '-initrd', str(work / 'guest.cpio.gz'), '-dtb', str(work / 'spi.dtb'),
           '-append', 'console=ttyAMA0,115200 rdinit=/init panic=1 loglevel=7',
           '-netdev', 'user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80,'
                      'hostfwd=tcp:127.0.0.1:%d-10.0.2.15:5555' % (p80, pctl),
           '-device', 'virtio-net-device,netdev=n0', '-device', 'virtio-rng-device']
    for i, name in enumerate(('flash', 'backup', 'userfs')):
        cmd += ['-drive', 'file=%s,format=raw,if=none,id=disk%d' % (run / ('lab_%s.raw' % name), i),
                '-device', 'virtio-blk-device,drive=disk%d' % i]
    (run / 'qemu_command_line.txt').write_text(' '.join(cmd) + '\n')
    log = open(run / 'vm.log', 'a')
    log.write(time.strftime('%FT%T%z ') + ' '.join(cmd) + '\n')
    log.flush()
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=log, stderr=log, cwd=run, start_new_session=True)
    info = {'pid': vm.pid, 'port80': p80, 'portctl': pctl, 'started': time.strftime('%FT%T%z'),
            'qemu': ' '.join(cmd)}
    (run / 'vm.json').write_text(json.dumps(info, indent=1))
    time.sleep(1.5)
    print(json.dumps({k: v for k, v in info.items() if k != 'qemu'}))


def stop(run):
    run = pathlib.Path(run).resolve()
    info = json.loads((run / 'vm.json').read_text())
    pid = info['pid']
    try:
        cmd = open('/proc/%d/cmdline' % pid, 'rb').read()
    except FileNotFoundError:
        print('VM already gone (pid %d)' % pid)
        return
    assert NAME.encode() in cmd and str(run).encode() in cmd, 'pid %d is not this lab VM' % pid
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
    run = pathlib.Path(run).resolve()
    info = json.loads((run / 'vm.json').read_text())
    tag = 'B16MARK%d' % int(time.time() * 1000)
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


def http(run, path, out=None):
    """One GET over the forwarded port; raw response (headers + body) written to <out> (default <run>/http_<path>.raw)."""
    run = pathlib.Path(run).resolve()
    if out is None:
        out = run / ('http_%s.raw' % (path.strip('/').replace('/', '_') or 'root'))
    info = json.loads((run / 'vm.json').read_text())
    r = sp.run(['curl', '-q', '--noproxy', '*', '-sS', '--http1.1', '--raw', '--connect-timeout', '5', '--max-time', '20',
                '-H', 'Host: 192.168.0.1', '-H', 'Connection: close', '-i',
                'http://127.0.0.1:%d%s' % (info['port80'], path)], capture_output=True)
    pathlib.Path(out).write_bytes(r.stdout)
    head = r.stdout.split(b'\r\n\r\n', 1)[0].decode('latin1', 'replace')
    print('GET %s -> curl exit %d, %d bytes' % (path, r.returncode, len(r.stdout)))
    for line in head.splitlines():
        if line.lower().startswith(('http/', 'server:', 'location:', 'content-type:', 'content-length:')):
            print('   ' + line)
    return r.returncode


def tail(run, n=40):
    data = pathlib.Path(run).resolve().joinpath('console.log').read_bytes().replace(b'\r', b'')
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
    elif a[0] == 'http':
        http(*a[1:4])
    elif a[0] == 'tail':
        tail(a[1], a[2] if len(a) > 2 else 40)
