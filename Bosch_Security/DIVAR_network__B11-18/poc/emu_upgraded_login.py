#!/usr/bin/env python3
"""Full-system QEMU boot of the B11-18 vendor rootfs + live PoC against the vendor upgrade daemon.

Target: Bosch DIVAR network V3.0.0.R.20190709 (Dahua NVR5X-4K code base), ARM (armel), rootfs partition
`romfs-x.squashfs.img` of the update package. Daemon under test: `/bin/upgraded -> busybox`
(applet `upgraded`, TCP 3800).

Steps (everything stays inside --out / the scratch rootfs; nothing is written elsewhere):
  1. the extracted vendor rootfs is wrapped into a gzip'd newc cpio initramfs; a small /lab directory
     (init + Debian virtio modules) is added;
  2. HARDWARE SHIM (scratch copy only): the Hi3536 kernel drivers that `upgraded` initialises before it
     binds its socket do not exist in QEMU. Two hardware-init functions of the scratch copy of
     /bin/busybox are replaced by `mov r0,#0; bx lr` (8 bytes each, see PATCHES). The authentication /
     protocol / socket / flashing code is NOT touched. Use --no-shim to reproduce the unmodified
     behaviour (the daemon exits during hardware init and never binds TCP 3800);
  3. boot: qemu-system-arm -M virt (Debian armmp kernel, TCG), user-net with restrict=on and ONE
     forward 127.0.0.1:<port> -> guest 192.168.1.101:3800;
  4. guest init starts `/bin/upgraded` (stdout = serial console) and the host waits for TCP 3800 to listen;
  5. the host sends Dahua upgrade-protocol LOGIN packets and records the replies and the daemon's
     own console messages; guest-side evidence (netstat, ps) is collected over the serial console.

Wire format (from busybox!upgraded disassembly 0x136170 / 0x136394): 32-byte header,
  [0] = command (0x10 or 0xa0 = login), [4:8] = body length (LE u32), [8:16] = user, [16:24] = password.
Reply: 32 bytes, [0] = 0x10 (echo) / 0xb0 (for 0xa0), [8] = 0 success / 1 failure.

Usage:
  ~/.conda/envs/iotverify/bin/python -I emu_upgraded_login.py --rootfs <scratch copy of romfs> --out <dir> [--no-shim]
"""
import argparse, hashlib, os, re, select, shlex, socket, struct, subprocess, time
from pathlib import Path

KERNEL = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
MODS = Path.home() / 'datasets/kernels/arm_virt/modules'
GUEST_IP, GUEST_PORT = '192.168.1.101', 3800
RET0 = bytes.fromhex('0000a0e31eff2fe1')            # mov r0,#0 ; bx lr
# (link address, expected original bytes, what it is)
PATCHES = [
    (0x0a7d50, '70402de9', 'libres!ResInit - needs /dev/dh_resource (Hi3536 resource driver); on failure it exits the process'),
    (0x088d9c, '07402de9', 'libdvr!InitDvrSystem - initialises ~30 Hi3536 device drivers; return value ignored by the caller'),
]
IMAGE_BASE = 0x8000                                     # busybox PT_LOAD vaddr ; file offset = VA - 0x8000

LAB_INIT = r'''#!/bin/sh
# LAB init for the QEMU run: minimal environment for the vendor daemon (see PATCHES in the driver).
export PATH=/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /dev
mknod /dev/null c 1 3
mknod /dev/console c 5 1
mknod /dev/ttyAMA0 c 204 64
mknod /dev/urandom c 1 9
mknod /dev/random c 1 8
mknod /dev/zero c 1 5
for m in virtio_mmio failover net_failover virtio_net; do insmod /lab/$m.ko; done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.101 netmask 255.255.255.0 up
echo '[LAB] eth0: ' $(ifconfig eth0 | grep 'inet addr')
echo '[LAB] starting vendor daemon: /bin/upgraded'
/bin/upgraded &
UP_PID=$!
echo "[LAB] upgraded pid=$UP_PID"
echo '[LAB] READY'
exec /bin/sh
'''


def login_pkt(cmd, user, password):
    assert len(user) <= 8 and len(password) <= 8
    return struct.pack('<BBBBI', cmd, 0, 0, 0, 0) + user.ljust(8, b'\0') + password.ljust(8, b'\0') + b'\0' * 8


def hexs(b):
    return ' '.join('%02x' % c for c in b)


def describe(resp):
    if len(resp) < 32:
        return 'short reply (%d bytes)' % len(resp)
    st = resp[8]
    if resp[0] == 0x10:
        return 'cmd 0x10 echo, status[8]=%d -> %s' % (st, 'LOGIN SUCCESS' if st == 0 else 'LOGIN REFUSED')
    if resp[0] == 0xb0:
        return 'cmd 0xb0, status[8]=%d sub[9]=%d -> %s' % (st, resp[9], 'LOGIN SUCCESS' if st == 0 else 'LOGIN REFUSED')
    return 'cmd 0x%02x, [8]=%d' % (resp[0], st)


class VM:
    def __init__(self, cmd, log):
        self.buf = b''
        self.all = b''                                    # cumulative serial output (for markers)
        self.log = open(log, 'wb')
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, bufsize=0)

    def pump(self):
        r, _, _ = select.select([self.p.stdout], [], [], 0)
        if r:
            d = os.read(self.p.stdout.fileno(), 65536)
            if d:
                self.buf += d
                self.all += d
                self.log.write(d)
                self.log.flush()

    def wait_console(self, mark, timeout, start=0):
        """Wait until `mark` appears in the serial output after byte offset `start`."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.pump()
            if mark in self.all[start:]:
                return True
        return False

    def wait_mark(self, mark, timeout):
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.pump()
            if mark in self.buf:
                return True
            if self.p.poll() is not None:
                return False
        return False

    def run(self, cmd, timeout=30):
        """Run a shell command on the serial console, return the output between the two markers."""
        self.pump()
        self.buf = b''
        self.p.stdin.write(('\n' + cmd + ' ; echo __END_$?__\n').encode())
        self.p.stdin.flush()
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.pump()
            if re.search(rb'__END_\d+__', self.buf[self.buf.find(b'\n') + 1:]):
                break
        out = re.sub(rb'\x1b\[[0-9;]*[A-Za-z]', b'', self.buf).decode('utf-8', 'replace').replace('\r', '')
        lines = out.split('\n')[1:]
        end = next((i for i, l in enumerate(lines) if re.search(r'__END_\d+__', l)), len(lines))
        return '\n'.join(lines[1:end]).strip('\n')

    def mark(self, text):
        """Print a marker on the serial console so the daemon's log lines can be attributed."""
        self.run('echo "[LAB] ---- %s ----"' % text, timeout=5)

    def stop(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        self.log.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rootfs', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--no-shim', action='store_true', help='boot the fully unmodified busybox')
    ap.add_argument('--pristine-busybox', help='restore this (unpatched squashfs) copy into the scratch rootfs first')
    a = ap.parse_args()
    root, out = Path(a.rootfs).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    assert root.name == 'romfs' and (root / 'bin/upgraded').is_symlink() and (root / 'bin/busybox').is_file()

    # 1. rootfs + /lab (idempotent)
    if (root / 'lab').exists():
        for f in (root / 'lab').iterdir():
            f.unlink()
        (root / 'lab').rmdir()
    (root / 'lab').mkdir()
    (root / 'lab/start').write_text(LAB_INIT)
    (root / 'lab/start').chmod(0o755)
    for m in ('virtio_mmio.ko', 'failover.ko', 'net_failover.ko', 'virtio_net.ko'):
        (root / 'lab' / m).write_bytes((MODS / m).read_bytes())

    # 2. hardware shim in the scratch copy
    bb = root / 'bin/busybox'
    if a.pristine_busybox:
        bb.write_bytes(Path(a.pristine_busybox).read_bytes())
    data = bytearray(bb.read_bytes())
    note = ['pristine sha256 of the scratch copy: %s%s' % (
        hashlib.sha256(data).hexdigest(), ' (nothing patched, --no-shim)' if a.no_shim else '')]
    if not a.no_shim:
        for va, expect, what in PATCHES:
            off = va - IMAGE_BASE
            assert bytes(data[off:off + 4]) == bytes.fromhex(expect), 'unexpected prologue at 0x%x' % va
            data[off:off + 8] = RET0
            note.append('patched VA 0x%06x (file 0x%06x): %s -> mov r0,#0; bx lr' % (va, off, what))
        note.append('emulation copy sha256: %s' % hashlib.sha256(data).hexdigest())
        bb.write_bytes(data)
    (out / 'shim.txt').write_text('\n'.join(note) + '\n')

    cpio = out / 'firmware.cpio.gz'
    with cpio.open('wb') as f:
        lst = subprocess.run(['find', '.', '-print0'], cwd=root, stdout=subprocess.PIPE, check=True).stdout
        names = sorted(x for x in lst.split(b'\0') if x)
        p1 = subprocess.Popen(['cpio', '--null', '-o', '--quiet', '-H', 'newc', '-R', '0:0'],
                              cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p2 = subprocess.Popen(['gzip', '-1'], stdin=p1.stdout, stdout=f)
        p1.stdin.write(b'\0'.join(names) + b'\0')
        p1.stdin.close()
        p2.wait()
        p1.wait()

    # 3. boot
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    hport = s.getsockname()[1]
    s.close()
    cmd = ['qemu-system-arm', '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '1024M', '-smp', '1',
           '-accel', 'tcg', '-nodefaults', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
           '-no-reboot', '-kernel', str(KERNEL), '-initrd', str(cpio),
           '-append', 'console=ttyAMA0,115200 rdinit=/lab/start loglevel=4 panic=-1 net.ifnames=0',
           '-pidfile', str(out / 'vm.pid'),
           '-netdev', 'user,id=l,restrict=on,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:%d-%s:%d'
                      % (hport, GUEST_IP, GUEST_PORT),
           '-device', 'virtio-net-device,netdev=l,mac=52:54:00:18:11:01']
    (out / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')
    vm = VM(cmd, out / 'console.log')
    transcript = []
    try:
        if not vm.wait_mark(b'[LAB] READY', 240):
            raise SystemExit('boot did not reach [LAB] READY:\n' + vm.buf[-2000:].decode('utf-8', 'replace'))
        # 4. wait for the daemon's listener (guest side; the slirp forward accepts on the host regardless)
        listening, t0 = False, time.time()
        while time.time() - t0 < 120:
            if re.search(r':0ED8\s+\S+\s+0A', vm.run('cat /proc/net/tcp', timeout=8)):      # port 3800 hex, TCP_LISTEN
                listening = True
                break
            if time.time() - t0 > 20 and not re.search(r'\bupgraded\b', vm.run('ps', timeout=8)):
                break                                           # daemon process is gone (unmodified binary)
            time.sleep(2)
        transcript.append('[i] %s guest 192.168.1.101:3800 forwarded to 127.0.0.1:%d (restrict=on); listener %s after %.0f s'
                          % (time.strftime('%F %T'), hport, 'UP' if listening else 'NOT UP', time.time() - t0))
        print(transcript[-1], flush=True)

        def hdr(cmd, body=b'', **kw):
            """32-byte upgrade-protocol header + body. kw: tag=[0xa:0xf] (5 bytes), total=[0x1c:0x20]."""
            h = bytearray(struct.pack('<BBBBI', cmd, 0, 0, 0, len(body)) + b'\0' * 24)
            if 'tag' in kw:
                h[0xa:0xa + len(kw['tag'])] = kw['tag']
            if 'total' in kw:
                h[0x1c:0x20] = struct.pack('<I', kw['total'])
            return bytes(h) + body

        def recv_some(c, n=32, wait=2.0):
            c.settimeout(wait)
            buf = b''
            try:
                while len(buf) < n:
                    d = c.recv(4096)
                    if not d:
                        break
                    buf += d
            except socket.timeout:
                pass
            return buf

        def idle():
            """Wait until the guest has no established connection on port 3800 (daemon back in select())."""
            for _ in range(20):
                if not re.search(r':0ED8\s+\S+\s+01', vm.run('cat /proc/net/tcp', timeout=8)):
                    return True
            return False

        def say(text):
            transcript.append(text)
            print(text, flush=True)

        def session(label, steps):
            """Run one TCP session = list of (description, bytes or None). Prints every reply."""
            idle()
            pos, t0 = len(vm.all), time.time()
            vm.mark(label)
            pos = len(vm.all)
            c = socket.create_connection(('127.0.0.1', hport), timeout=10)
            say('[%s] new TCP connection to 127.0.0.1:%d -> guest :3800' % (label, hport))
            for i, (desc, data, wait) in enumerate(steps):
                if data:
                    c.sendall(data)
                resp = recv_some(c, wait=wait)
                say('[%s] step %d: %s -> %s | %s' % (
                    label, i + 1, desc, 'NO REPLY' if not resp else 'reply %d bytes: %s' % (len(resp), hexs(resp)),
                    '' if not resp else describe(resp)))
            c.close()
            time.sleep(1.5)
            vm.wait_console(b'Login Out', 25, pos)
            raw = re.sub(rb'\x1b\[[0-9;]*[A-Za-z]', b'', vm.all[pos:]).decode('utf-8', 'replace').replace('\r', '')
            daemon = [l.replace('~ # ', '').strip() for l in raw.split('\n')]
            daemon = [l for l in daemon if l.startswith('UPGRADED_')]   # shell prompt may interleave on the console
            say('[%s] daemon console messages (serial):' % label)
            for l in daemon:
                transcript.append('    ' + l)
                print('    ' + l, flush=True)

        JUNK = b'DH\x03\x04' + b'\xa5' * 60                      # 64 bytes: magic of a package + filler
        START = hdr(0xc7, tag=b'start', total=64)              # "start" package, announced size 64
        DATA = hdr(0xc7, JUNK)                                 # one 64-byte data packet
        PROBE = hdr(0xc7, tag=b'zzzzz')                        # 0xc7 header with a tag that is not "End"
        A1 = hdr(0xa1)                                         # alive package
        if listening:
            session('test1 root/wrongps1 (REFUSED login)', [
                ('login user=root pass=wrongps1', login_pkt(0x10, b'root', b'wrongps1'), 2.0),
                ('same connection: "start" package (total=64)', START, 2.0),
                ('same connection: 64 data bytes', DATA, 2.0)])
            session('test2 dahua/wrongps1 (REFUSED login)', [
                ('login user=dahua pass=wrongps1', login_pkt(0x10, b'dahua', b'wrongps1'), 2.0)])
            session('test3 dahua/dahua cmd 0x10 (hard-coded pair)', [
                ('login user=dahua pass=dahua', login_pkt(0x10, b'dahua', b'dahua'), 25.0),
                ('same connection: "start" package (total=64)', START, 25.0),
                ('same connection: 64 data bytes', DATA, 3.0),
                ('same connection: 0xc7 header without "End" tag (closes the transfer, no install)', PROBE, 3.0)])
            session('test4 dahua/dahua cmd 0xa0 (hard-coded pair)', [
                ('login cmd=0xa0 user=dahua pass=dahua', login_pkt(0xa0, b'dahua', b'dahua'), 25.0)])
            session('test5 dahua/dahua + keep-alive 0xa1', [
                ('login user=dahua pass=dahua', login_pkt(0x10, b'dahua', b'dahua'), 25.0),
                ('same connection: alive package 0xa1', A1, 3.0)])
            session('test6 no login (control)', [
                ('no login, directly "start" package (total=64)', START, 2.0),
                ('same connection: 64 data bytes', DATA, 2.0)])
        # 5. guest-side evidence
        evi = []
        for c in ('uname -m', 'netstat -lnt', 'ps | grep upgraded', 'cat /proc/net/tcp | grep -v EE0A', 'md5sum /bin/busybox'):
            evi.append('# $ %s\n%s' % (c, vm.run(c)))
        (out / 'guest_evidence.txt').write_text('\n'.join(evi) + '\n')
        print('\n'.join(evi))
    finally:
        vm.stop()
        (out / 'transcript.txt').write_text('\n'.join(transcript) + '\n')
    left = subprocess.run(['pgrep', '-a', 'qemu-system'], stdout=subprocess.PIPE).stdout.decode()
    print('VM stopped rc=%s; qemu processes of this job left: %r' % (vm.p.returncode, [l for l in left.splitlines() if 'B11-18' in l]))


if __name__ == '__main__':
    main()
