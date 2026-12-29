#!/usr/bin/env python3
"""B08-04 PoC, level 1: boot the vendor rootfs in full-system QEMU (MIPS32 BE, Malta).

Same construction as the Codex record in emulation_evidence/ (vendor CPIO unchanged +
a small lab CPIO appended, Debian 4.19 Malta kernel, substitute NIC modules), plus
the three upgrade containers and /lab/gate.sh, which replays the vendor
SNUpgradeFileCheck command sequence inside the guest.

Usage: run_vm.py <root.cpio> <kdir> <images_dir> <work_dir> <out_dir>
  <kdir>       directory with vmlinux-4.19.0-21-4kc-malta and modules/{mii,pcnet32}.ko
  <images_dir> holds orig.imag, tampered_stale_crc.imag, tampered.imag (copied into the guest)
  <work_dir>   scratch for boot.cpio.gz (inside report_dir/_work)
  <out_dir>    console.log, http.raw, telnet.log, manual.json, run.log

The VM is started with restrict=on user networking; only 127.0.0.1:<port> forwards to the
guest's uhttpd (8000) and telnetd (8088). It is terminated as soon as the PoC transcript is
complete; a leftover check for this script's own QEMU is written to manual.json.
"""
import gzip
import os
import re
import shutil
import socket
import struct
import subprocess as sp
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def log(fh, msg):
    line = '%s %s' % (now(), msg)
    print(line, flush=True)
    fh.write(line + '\n')
    fh.flush()


def cpio_newc(entries):
    """entries: list of (name, mode, data bytes or None for a directory)"""
    out = bytearray()
    ino = 100
    for name, mode, data in entries:
        ino += 1
        size = 0 if data is None else len(data)
        # c_mode of a newc entry carries the type bits (S_IFREG 0o100000) or the kernel drops the file
        fields = [ino, mode | (0 if data is None else 0o100000), 0, 0, 1, 0, size, 0, 0, 0, 0, len(name) + 1, 0]
        out += b'070701' + b''.join(b'%08X' % f for f in fields) + name.encode() + b'\0'
        out += b'\0' * ((-len(out)) % 4)
        if data is not None:
            out += data
        out += b'\0' * ((-len(out)) % 4)
    out += b'070701' + b''.join(b'%08X' % f for f in [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 11, 0]) \
        + b'TRAILER!!!\0'
    out += b'\0' * ((-len(out)) % 512)
    return bytes(out)


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def telnet_root(port):
    """Minimal telnet client: user "root", an empty password, then two commands.
    Every telnet option the server offers is refused (DONT/WONT). Returns a printable
    transcript of everything the client sent and received."""
    transcript = bytearray()

    def iac_split(d):
        """returns (payload bytes, refusal reply) for one received chunk"""
        payload, reply, i = bytearray(), bytearray(), 0
        while i < len(d):
            if d[i] != 0xFF:
                payload.append(d[i])
                i += 1
            elif i + 1 < len(d) and d[i + 1] == 0xFF:
                payload.append(0xFF)
                i += 2
            elif i + 2 < len(d):
                cmd, opt = d[i + 1], d[i + 2]
                if cmd in (0xFB, 0xFC):       # WILL / WONT  -> DONT
                    reply += bytes([0xFF, 0xFE, opt])
                elif cmd in (0xFD, 0xFE):     # DO / DONT    -> WONT
                    reply += bytes([0xFF, 0xFC, opt])
                i += 3
            else:
                break
        return bytes(payload), bytes(reply)

    def show(b):
        return bytes(0x2E if (c < 0x20 and c not in (0x0A, 0x09)) or c > 0x7E else c for c in b)

    def recv_until(s, marks, limit):
        buf, end = bytearray(), time.monotonic() + limit
        s.settimeout(1.0)
        while time.monotonic() < end:
            try:
                d = s.recv(4096)
            except socket.timeout:
                continue
            if not d:
                break
            payload, reply = iac_split(d)
            if reply:
                s.sendall(reply)
            buf += payload
            transcript.extend(show(payload))
            if any(m in bytes(buf) for m in marks):
                break
        return bytes(buf)

    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=10)
    except OSError as e:
        return '[client] connect to 127.0.0.1:%d failed: %s' % (port, e)
    with s:
        transcript += b'[client] connected to 127.0.0.1:%d\n' % port
        if b'login:' not in recv_until(s, [b'login:'], 25):
            transcript += b'\n[client] no login prompt\n'
            return bytes(transcript).decode('latin1')
        s.sendall(b'root\n')
        transcript += b'[client] sent username: root\n'
        if b'assword' in recv_until(s, [b'assword'], 15):
            s.sendall(b'\n')
            transcript += b'[client] sent password: <empty line>\n'
        time.sleep(2)
        recv_until(s, [b'# '], 5)
        transcript += b'\n[client] sent: cat /etc/passwd; grep ^Uid: /proc/self/status; echo @@TELNET-DONE\n'
        s.sendall(b'cat /etc/passwd; grep ^Uid: /proc/self/status; echo @@TELNET-DONE\n')
        recv_until(s, [b'@@TELNET-DONE\r\n', b'@@TELNET-DONE\n'], 20)
        time.sleep(1)
        recv_until(s, [], 2)
    return bytes(transcript).decode('latin1')


def main():
    root_cpio, kdir, images, work, out = [Path(a).resolve() for a in sys.argv[1:6]]
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    runlog = (out / 'run.log').open('w')
    own = str(out)  # this run's paths appear in the QEMU command line
    def own_qemu():
        return [l for l in sp.run(['pgrep', '-a', 'qemu-system'], stdout=sp.PIPE, text=True).stdout.splitlines()
                if own in l]
    assert not own_qemu(), 'a VM of this report is already running'
    try:
        runlog.write('# host %s, qemu: %s\n' % (sp.run(['hostname'], stdout=sp.PIPE, text=True).stdout.strip(),
                                                 sp.run(['qemu-system-mips', '--version'], stdout=sp.PIPE, text=True).stdout.splitlines()[0]))
    except Exception:
        pass

    entries = [('lab', 0o040755, None)]
    for src, dst, mode in ((HERE / 'guest_init.sh', 'lab/init', 0o755),
                           (HERE / 'guest_gate.sh', 'lab/gate.sh', 0o755),
                           (kdir / 'modules' / 'mii.ko', 'lab/mii.ko', 0o644),
                           (kdir / 'modules' / 'pcnet32.ko', 'lab/pcnet32.ko', 0o644)):
        entries.append((dst, mode, src.read_bytes()))
    for name in ('orig.imag', 'tampered_stale_crc.imag', 'tampered.imag'):
        entries.append(('lab/' + name, 0o644, (images / name).read_bytes()))
    lab = cpio_newc(entries)
    boot = work / 'boot.cpio.gz'
    boot.write_bytes(gzip.compress(root_cpio.read_bytes() + lab, compresslevel=1))
    log(runlog, 'boot.cpio.gz %d bytes (vendor cpio %d + lab cpio %d)' % (
        boot.stat().st_size, root_cpio.stat().st_size, len(lab)))

    p_http, p_telnet = free_port(), free_port()
    cmd = [shutil.which('qemu-system-mips'), '-M', 'malta', '-cpu', '24Kf', '-m', '512M', '-smp', '1',
           '-accel', 'tcg', '-nodefaults', '-display', 'none', '-monitor', 'none', '-no-reboot',
           '-serial', 'file:' + str(out / 'console.log'),
           '-kernel', str(kdir / 'vmlinux-4.19.0-21-4kc-malta'), '-initrd', str(boot),
           '-append', 'console=ttyS0,115200 rootfstype=ramfs rdinit=/lab/init panic=-1 loglevel=7',
           '-netdev', 'user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart=192.168.0.15,'
           'hostfwd=tcp:127.0.0.1:%d-192.168.0.15:8000,hostfwd=tcp:127.0.0.1:%d-192.168.0.15:8088' % (p_http, p_telnet),
           '-device', 'pcnet,netdev=lan,mac=52:54:00:08:04:01', '-pidfile', str(work / 'vm.pid')]
    record = dict(start=now(), command=cmd,
                  host_port_http=p_http, host_port_telnet=p_telnet, checks=[])
    log(runlog, 'COMMAND ' + ' '.join(cmd))
    t0 = time.monotonic()
    with (out / 'qemu.stderr').open('wb') as err:
        proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=err, cwd=str(work))
        record['pid'] = proc.pid
        log(runlog, 'QEMU pid %d' % proc.pid)
        try:
            console = out / 'console.log'
            seen = 0
            done = False
            while time.monotonic() - t0 < 150 and proc.poll() is None:
                time.sleep(1.0)
                if not console.exists():
                    continue
                data = console.read_bytes()
                if b'@@GATE-END' in data or b'Kernel panic' in data:
                    done = b'@@GATE-END' in data
                    break
            record['gate_done'] = done
            record['gate_elapsed_s'] = round(time.monotonic() - t0, 1)
            log(runlog, 'gate transcript complete: %s after %.1f s' % (done, time.monotonic() - t0))

            curl = ['curl', '-q', '--noproxy', '*', '--http1.1', '--raw', '-i', '-v', '--connect-timeout', '3',
                    '--max-time', '8', '-H', 'Host: 192.168.0.1', '-H', 'Connection: close',
                    'http://127.0.0.1:%d/' % p_http]
            res = sp.run(curl, capture_output=True, timeout=15)
            (out / 'http.raw').write_bytes(res.stdout)
            (out / 'curl.log').write_bytes(res.stderr)
            record['checks'].append(dict(tag='GET / (uhttpd :8000 via hostfwd)', rc=res.returncode,
                                         bytes=len(res.stdout), status=res.stdout.split(b'\r\n', 1)[0][:60].decode('latin1')))
            log(runlog, 'HTTP %s' % record['checks'][-1])

            record['checks'].append(dict(tag='telnet :8088 via hostfwd, user root, empty password'))
            tr = telnet_root(p_telnet)
            (out / 'telnet.log').write_text(tr)
            log(runlog, 'telnet transcript %d bytes, uid0=%s' % (len(tr), bool(re.search(r'Uid:\s+0\s+0\s+0\s+0', tr))))
        finally:
            if proc.poll() is None:
                log(runlog, 'SIGTERM to own pid %d' % proc.pid)
                proc.terminate()
                try:
                    proc.wait(10)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            record.update(end=now(), qemu_rc=proc.returncode, elapsed_s=round(time.monotonic() - t0, 1))
            time.sleep(1)
            record['own_qemu_left'] = own_qemu()
            log(runlog, 'qemu exit %s, elapsed %.1f s, own QEMU left: %s' % (
                proc.returncode, record['elapsed_s'], record['own_qemu_left']))
            (out / 'manual.json').write_text(__import__('json').dumps(record, indent=1) + '\n')
    runlog.close()


if __name__ == '__main__':
    main()
