#!/usr/bin/env python3
"""B08-17 — full-system QEMU emulation harness for the Biamp Vidi 250 firmware update PoC.

Builds an initramfs from the extracted vendor partitions (rootfs=/, miservice=/config, customer=/customer,
nothing modified) plus the lab hook /lab/start, boots it on qemu-system-arm -M virt with the Debian armmp
kernel, exposes two PCI 16550 UARTs as the camera's control UART (/dev/ttyS3) and HID gadget (/dev/hidg0),
then drives the vendor /customer/ipcamera through the unauthenticated KS-protocol upgrade sequence.

usage:
  run_emu.py --work <dir with rootfs/ miservice/ customer/> --out <run dir> [--image forged.bin]
             [--size-only] [--query-only] [--hold 20] [--shell-cmd 'ls -l /dev/ttyS*']
"""
import argparse, os, pathlib, shutil, socket, struct, subprocess as sp, sys, time

HERE = pathlib.Path(__file__).resolve().parent
KDIR = pathlib.Path.home() / 'datasets/kernels/arm_virt'
QEMU = 'qemu-system-arm'


def newc(ramfs: pathlib.Path, out: pathlib.Path):
    """minimal newc cpio writer (dirs, regular files, symlinks)"""
    def rec(name, mode, data, ino, rmaj=0, rmin=0, nlink=1):
        names = name.encode() + b'\0'
        hdr = b'070701' + b''.join(b'%08X' % v for v in (ino, mode, 0, 0, nlink, 0, len(data), 0, 0, rmaj, rmin, len(names), 0))
        blob = hdr + names
        blob += b'\0' * ((-len(blob)) % 4)
        blob += data + b'\0' * ((-len(data)) % 4)
        return blob
    buf = bytearray()
    ino = 100
    for p in [ramfs] + sorted(ramfs.rglob('*')):
        rel = '.' if p == ramfs else str(p.relative_to(ramfs))
        if p.is_symlink():
            mode = 0o120000 | 0o777
            buf += rec(rel, mode, os.readlink(p).encode(), ino)
        elif p.is_dir():
            buf += rec(rel, 0o040000 | (p.stat().st_mode & 0o7777), b'', ino, nlink=2)
        elif p.is_file():
            buf += rec(rel, 0o100000 | (p.stat().st_mode & 0o7777), p.read_bytes(), ino)
        ino += 1
    buf += rec('TRAILER!!!', 0, b'', ino)
    buf += b'\0' * ((-len(buf)) % 512)
    out.write_bytes(buf)


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def telnet_cmd(port, cmd, wait=6.0):
    s = socket.create_connection(('127.0.0.1', port), timeout=3)
    s.settimeout(0.3)
    out = b''
    end = time.time() + wait
    sent = False
    while time.time() < end:
        try:
            d = s.recv(4096)
        except socket.timeout:
            if not sent and time.time() > end - wait + 2.0:
                s.sendall(cmd.encode() + b'\n'); sent = True
            continue
        if not d:
            break
        # answer telnet negotiation: DO -> WONT, WILL -> DO, DONT -> WONT
        while d[:1] == b'\xff' and len(d) >= 3:
            c, o = d[1], d[2]
            s.sendall(b'\xff' + ({253: 252, 251: 253, 254: 252}.get(c, 252)).to_bytes(1, 'big') + bytes([o]))
            d = d[3:]
        out += d
    s.close()
    return out.decode('utf-8', 'replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--image')
    ap.add_argument('--size-only', action='store_true')
    ap.add_argument('--query-only', action='store_true')
    ap.add_argument('--hold', type=int, default=0)
    ap.add_argument('--shell-cmd', action='append', default=[])
    ap.add_argument('--mid-shell-cmd', action='append', default=[], help='run in the guest between image upload and the complete frame')
    ap.add_argument('--checksum', default=None)
    ap.add_argument('--boot-wait', type=int, default=40, help='seconds after QEMU start before the PoC runs')
    ap.add_argument('--ramfs-reuse', action='store_true')
    a = ap.parse_args()
    work = pathlib.Path(a.work).resolve()
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ramfs = out / 'ramfs'
    if not a.ramfs_reuse or not ramfs.exists():
        if ramfs.exists():
            shutil.rmtree(ramfs)
        ramfs.mkdir()
        for sub, dst in (('rootfs', '.'), ('miservice', 'config'), ('customer', 'customer')):
            dstp = ramfs / dst
            dstp.mkdir(parents=True, exist_ok=True)
            sp.run(['cp', '-a', str(work / sub) + '/.', str(dstp) + '/'], check=True)
        (ramfs / 'lab').mkdir()
        for m in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
            shutil.copy(KDIR / 'modules' / (m + '.ko'), ramfs / 'lab' / (m + '.ko'))
        shutil.copy(HERE / 'lab_start.sh', ramfs / 'lab' / 'start')
        os.chmod(ramfs / 'lab' / 'start', 0o755)
        newc(ramfs, out / 'virt.cpio')
        print('initramfs:', (out / 'virt.cpio').stat().st_size, 'bytes')
    tport = free_port()
    cmd = [QEMU, '-name', 'B08-17-poc', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-smp', '2', '-m', '512M',
           '-accel', 'tcg', '-nodefaults', '-display', 'none', '-monitor', 'none', '-no-reboot',
           '-kernel', str(KDIR / 'vmlinuz-6.1.0-50-armmp'), '-initrd', str(out / 'virt.cpio'),
           '-append', 'console=ttyAMA0,115200 rdinit=/lab/start loglevel=4 net.ifnames=0 panic=-1',
           '-serial', 'file:' + str(out / 'console.log'),
           '-chardev', f'socket,id=ks0,path={out}/ks.sock,server=on,wait=off', '-device', 'pci-serial,chardev=ks0',
           '-chardev', f'socket,id=hid0,path={out}/hid.sock,server=on,wait=off', '-device', 'pci-serial,chardev=hid0',
           '-netdev', f'user,id=lab,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{tport}-192.168.0.1:23',
           '-device', 'virtio-net-device,netdev=lab,mac=52:54:00:08:17:01',
           '-pidfile', str(out / 'vm.pid')]
    import shlex
    (out / 'qemu_command.txt').write_text(shlex.join(cmd) + '\n')
    log = open(out / 'qemu.log', 'wb')
    t0 = time.time()
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT)
    print('qemu pid', vm.pid, 'telnet 127.0.0.1:%d -> guest:23' % tport, flush=True)
    try:
        time.sleep(a.boot_wait)
        for c in a.shell_cmd:
            r = telnet_cmd(tport, c)
            (out / 'guest_cmd.log').open('a').write('$ ' + c + '\n' + r + '\n')
            print(r[-1500:], flush=True)
        poc = [sys.executable, str(HERE / 'ks_poc.py'), '--ks', str(out / 'ks.sock'), '--hid', str(out / 'hid.sock'),
               '--image', a.image or '-', '--log', str(out / 'poc.log')]
        if a.query_only:
            sp.run(poc + ['--phase', 'query'])
        elif a.image:
            if a.mid_shell_cmd:
                sp.run(poc + ['--phase', 'data'] + (['--size-only'] if a.size_only else []))
                for c in a.mid_shell_cmd:
                    r = telnet_cmd(tport, c)
                    (out / 'guest_cmd.log').open('a').write('$ ' + c + '\n' + r + '\n')
                    print(r[-1800:], flush=True)
                extra = ['--checksum', a.checksum] if a.checksum is not None else []
                sp.run(poc + ['--phase', 'complete'] + (['--size-only'] if a.size_only else []) + extra)
            else:
                sp.run(poc + (['--size-only'] if a.size_only else []))
        if a.hold:
            time.sleep(a.hold)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(10)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
        log.close()
        print('qemu exit', vm.returncode, 'elapsed %.1fs' % (time.time() - t0))


if __name__ == '__main__':
    main()
