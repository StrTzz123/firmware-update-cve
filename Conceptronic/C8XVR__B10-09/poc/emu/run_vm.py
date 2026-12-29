#!/usr/bin/env python3
"""B10-09 - full-system emulation of the vendor initramfs (rootfs #1 of digicap.dav).

usage: python3 -I run_vm.py <workdir> <kernel_dir> <outdir> [1|2]

  <workdir>    directory produced by poc/unpack.py (needs part<N>/initramfs.cpio, part<N>/*)
  <kernel_dir> e.g. ~/datasets/kernels/arm_virt  (vmlinuz-6.1.0-50-armmp)
  <outdir>     where console.log / run.json are written

What it does (the vendor kernel cannot boot on any QEMU machine type, see emulation_evidence/):
  * builds an initramfs = the vendor initramfs CPIO (unmodified) + /lab/{early,observe} + the 8 files of
    the vendor CramFS pre-placed under /home/hik (the Debian test kernel has no CramFS support and the
    VM has no MTD/hikded devices);
  * boots it with a generic Debian armmp kernel on qemu-system-arm virt (no network, serial on a UNIX socket);
  * records the serial console, then types a few commands into the console shell that the vendor
    inittab spawns (`::respawn:-/bin/sh`).
QEMU is terminated by this script; nothing is left running.
"""
import datetime
import hashlib
import json
import os
import re
import shlex
import signal
import socket
import stat
import subprocess
import sys
import time
from itertools import count
from pathlib import Path

S_IFDIR, S_IFREG = stat.S_IFDIR, stat.S_IFREG
CRAMFS_FILES = ['WebComponents.exe', 'gui_res.tar.lzma', 'new_10.bin', 'player.zip', 'start.sh',
                'sys_app.tar.lzma', 'uImage', 'webs.tar.lzma']
HERE = Path(__file__).resolve().parent
CONSOLE_CMDS = [
    'id',
    'echo "console=$(cat /proc/cmdline)"',
    'awk \'/respawn/ {print "inittab:" NR ": " $0}\' /etc/inittab',
    'cd /etc/rcS.d',
    'awk \'/ded|start.sh/{print NR": "$0}\' S90start_cramfs',
    'ls -l /dev/hikded /dev/mtdblock1 /home/start.sh',
    '/bin/ded -d /home/hik/start.sh /home/start.sh',
    'echo "ded exit=$?"',
    'ls -l /home/start.sh',
    # typed as "LAB_CMD_"DONE so that the terminal echo of the command line is not the end marker
    'echo "LAB_CMD_"DONE',
]
END_MARK = b'\nLAB_CMD_DONE\n'


def cpio_add(f, ino, name, mode, data=b''):
    key = name.encode() + b'\0'
    fields = (next(ino), mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(key), 0)
    f.write(b'070701' + b''.join(b'%08x' % x for x in fields) + key)
    f.write(bytes(-f.tell() % 4))
    f.write(data)
    f.write(bytes(-f.tell() % 4))


def build_initramfs(work, n):
    ino = count(100000)
    out = work / ('guest%s.cpio' % n)
    with out.open('wb') as f:
        f.write((work / ('part%s' % n) / 'initramfs.cpio').read_bytes())
        cpio_add(f, ino, 'lab', S_IFDIR | 0o755)
        for script in ('early', 'observe'):
            cpio_add(f, ino, 'lab/' + script, S_IFREG | 0o755, (HERE / (script + '.sh')).read_bytes())
        for name in CRAMFS_FILES:
            cpio_add(f, ino, 'home/hik/' + name, S_IFREG | (0o755 if name == 'start.sh' else 0o644),
                     (work / ('part%s' % n) / name).read_bytes())
        cpio_add(f, ino, 'TRAILER!!!', 0)
        f.write(bytes(-f.tell() % 512))
    return out


def clean(raw):
    raw = re.sub(rb'\x1b\[[0-9;?]*[A-Za-z]', b'', raw)
    raw = re.sub(rb'\x1b[()][0-9A-B]', b'', raw)
    return raw.replace(b'\r\n', b'\n').replace(b'\r', b'')


def main():
    work, kdir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    n = sys.argv[4] if len(sys.argv) > 4 else '1'
    kernel = kdir / 'vmlinuz-6.1.0-50-armmp'
    out.mkdir(parents=True, exist_ok=True)
    initrd = build_initramfs(work, n)
    sock = out / 'serial.sock'
    if sock.exists():
        sock.unlink()
    cmd = ['qemu-system-arm', '-name', 'B10-09-report', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15',
           '-accel', 'tcg,thread=single', '-smp', '1', '-m', '512M', '-nodefaults', '-no-user-config',
           '-display', 'none', '-monitor', 'none', '-serial', 'unix:%s,server=on,wait=off' % sock,
           '-no-reboot', '-kernel', str(kernel), '-initrd', str(initrd),
           '-append', 'console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7']
    info = {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'rootfs': 'rootfs' + n,
            'kernel': str(kernel), 'kernel_sha256': hashlib.sha256(kernel.read_bytes()).hexdigest(),
            'vendor_initramfs_sha256': hashlib.sha256((work / ('part%s' % n) / 'initramfs.cpio').read_bytes()).hexdigest(),
            'cmd': shlex.join(cmd), 'console_commands': CONSOLE_CMDS}
    raw = bytearray()
    ts = time.monotonic()

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)

    def wait_mark(mark, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end and p.poll() is None:
            if mark in clean(bytes(raw)):
                return True
            try:
                data = conn.recv(65536)
            except socket.timeout:
                continue
            if not data:
                break
            raw.extend(data)
        return False

    with (out / 'qemu.log').open('wb') as errlog, subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=errlog, stderr=errlog) as p:
        info['pid'] = p.pid
        print('qemu pid %d' % p.pid, flush=True)
        conn = None
        try:
            for _ in range(100):
                try:
                    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    conn.settimeout(0.5)
                    conn.connect(str(sock))
                    break
                except OSError:
                    conn.close()
                    conn = None
                    time.sleep(0.1)
            if conn is None:
                raise RuntimeError('cannot connect to serial socket')
            info['snapshot'] = wait_mark(b'=== LAB_SNAPSHOT_END ===\n', 60)
            if info['snapshot']:
                time.sleep(3)
                for c in CONSOLE_CMDS:
                    conn.sendall(c.encode() + b'\n')
                    time.sleep(0.8)
                info['commands_done'] = wait_mark(END_MARK, 40)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            if conn:
                conn.close()
            info.update(exit=p.returncode, elapsed_s=round(time.monotonic() - ts, 1), stopped_by_runner=True)
            (out / 'console.log').write_bytes(bytes(raw))
            (out / 'run.json').write_text(json.dumps(info, indent=2) + '\n')
    text = clean(bytes(raw)).decode('utf-8', 'replace')
    (out / 'console_clean.log').write_text(text)
    begin = text.find('=== LAB_SNAPSHOT_BEGIN ===')
    print(info)
    print(text[begin:] if begin >= 0 else text[-3000:])
    return 0 if info.get('commands_done') else 1


if __name__ == '__main__':
    sys.exit(main())
