#!/usr/bin/env python3
"""Run ONE isolated QEMU guest for B14-23 and keep its serial console open for scripted input.

Start inside a private user + network namespace, so the guest can reach only this process
(nothing on the LAN/Internet) -- slirp's "host" 10.0.2.2 is the loopback of that namespace:

    unshare -Urn sh -c 'ip link set lo up; exec python3 -I run_vm.py <emu_dir> <log_dir> [<max_seconds>]'

  emu_dir : linux (Debian arm64 kernel), boot.cpio (vendor initramfs + lab layer), sd.raw, forge/*.bin
  log_dir : console.log (raw serial bytes), qemu.cmd, qemu.stderr, tftp.log, vm.json

Console input : write bytes to the FIFO <emu_dir>/console.in   (console.py send ...)
Stop          : create the file <emu_dir>/console.stop          (console.py stop)

A tiny read-only TFTP server on 127.0.0.1:6969 serves <emu_dir>/forge/ (the "attacker's" TFTP server).
The vendor kernel is not used: it has no driver for the QEMU virt PL011 UART.
"""
import json
import os
import shlex
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

TFTP_PORT = 6969


def tftp_server(root, log):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', TFTP_PORT))
    s.settimeout(1)

    def note(msg):
        with log.open('a') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))

    note('tftp server ready on 127.0.0.1:%d serving %s' % (TFTP_PORT, root))

    def transfer(data, addr):
        op = struct.unpack('!H', data[:2])[0]
        i = data.index(b'\0', 2)
        name = data[2:i].decode('latin-1')
        rest = data[i + 1:]
        mode = rest[:rest.index(b'\0')].decode('latin-1')
        opts = rest[rest.index(b'\0') + 1:].decode('latin-1')
        note('%s from %s:%d name=%r mode=%s options=%r' % (
            {1: 'RRQ', 2: 'WRQ'}.get(op, 'op%d' % op), addr[0], addr[1], name, mode, opts.strip('\0')))
        if op != 1:
            return
        fname = name.replace(':', '').lstrip('/').split('/')[-1]
        path = root / fname
        if '/' in fname or not path.is_file():
            note('  -> file not found: %s' % fname)
            t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            t.sendto(struct.pack('!HH', 5, 1) + b'File not found\0', addr)
            return
        blob = path.read_bytes()
        blk = 1
        off = 0
        t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        t.connect(addr)
        t.settimeout(3)
        while True:
            chunk = blob[off:off + 512]
            pkt = struct.pack('!HH', 3, blk & 0xffff) + chunk
            acked = False
            for _attempt in range(12):
                t.send(pkt)
                try:
                    ack = t.recv(2048)
                except socket.timeout:
                    continue
                if ack[:2] == b'\x00\x04' and struct.unpack('!H', ack[2:4])[0] == (blk & 0xffff):
                    acked = True
                    break
                if ack[:2] == b'\x00\x05':
                    note('  -> client error: %r' % ack[4:64])
                    return
            if not acked:
                note('  -> timeout at block %d of %s' % (blk, fname))
                return
            if len(chunk) < 512:
                note('  -> sent %d bytes of %s in %d block(s)' % (len(blob), fname, blk))
                return
            blk += 1
            off += 512

    while True:
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            continue
        except OSError:
            return
        threading.Thread(target=transfer, args=(data, addr), daemon=True).start()


def run_tcp_job(spec, log, raw):
    """Connect, run steps ({"send": "...", "wait": s} | {"wait": s}), keep raw + readable transcripts.
    Telnet negotiation is answered minimally (DO -> WONT, WILL -> DONT) and stripped from the text."""
    s = socket.create_connection((spec.get('host', '127.0.0.1'), int(spec['port'])), timeout=5)
    s.settimeout(0.5)
    text = bytearray()

    def drain(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                d = s.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                text += b'\n[lab: socket error]\n'
                return False
            if not d:
                text += b'\n[lab: closed by peer]\n'
                return False
            raw.write(d)
            resp = bytearray()
            i = 0
            while i < len(d):
                if d[i] == 255 and i + 1 < len(d):
                    c = d[i + 1]
                    if c in (251, 252, 253, 254):  # WILL / WONT / DO / DONT -> DONT / WONT
                        if i + 2 >= len(d):
                            break
                        resp += bytes([255, 252 if c == 253 else 254, d[i + 2]])
                        i += 3
                        continue
                    if c == 250:                   # SB ... IAC SE
                        j = d.find(b'\xff\xf0', i)
                        if j < 0:
                            break
                        i = j + 2
                        continue
                    i += 2
                    continue
                text.append(d[i])
                i += 1
            if resp:
                s.sendall(resp)
        return True

    for step in spec['steps']:
        if 'send' in step:
            s.sendall(step['send'].encode())
        if not drain(float(step.get('wait', 2.0))):
            break
    try:
        s.close()
    except OSError:
        pass
    log.write_bytes(b'$ job: ' + json.dumps(spec).encode() + b'\n' +
                    bytes(text).replace(b'\r\n', b'\n').replace(b'\r', b'') + b'\n')


def job_runner(jobs):
    jobs.mkdir(exist_ok=True)
    while True:
        time.sleep(0.5)
        for job in sorted(jobs.glob('*.json')):
            stem = job.stem
            try:
                spec = json.loads(job.read_text())
                with (jobs / (stem + '.raw')).open('wb') as raw:
                    run_tcp_job(spec, jobs / (stem + '.log'), raw)
            except Exception as exc:  # keep the runner alive; the failure is part of the record
                with (jobs / (stem + '.log')).open('ab') as f:
                    f.write(('[lab: job failed: %r]\n' % (exc,)).encode())
            job.rename(jobs / (stem + '.done'))


def main():
    E = Path(sys.argv[1]).resolve()
    L = Path(sys.argv[2]).resolve()
    limit = float(sys.argv[3]) if len(sys.argv) > 3 else 900
    L.mkdir(parents=True, exist_ok=True)
    fifo = E / 'console.in'
    stop = E / 'console.stop'
    if stop.exists():
        stop.unlink()
    if not fifo.exists():
        os.mkfifo(fifo)
    threading.Thread(target=tftp_server, args=(E / 'forge', L / 'tftp.log'), daemon=True).start()
    threading.Thread(target=job_runner, args=(E / 'jobs',), daemon=True).start()

    cmd = ['qemu-system-aarch64', '-M', 'virt,gic-version=3', '-cpu', 'cortex-a57', '-smp', '4',
           '-m', '2048', '-accel', 'tcg', '-nodefaults', '-display', 'none', '-monitor', 'none',
           '-serial', 'stdio', '-no-reboot',
           '-kernel', str(E / 'linux'), '-initrd', str(E / 'boot.cpio'),
           '-append', 'earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 loglevel=7 panic=-1 net.ifnames=0',
           '-device', 'virtio-rng-pci', '-device', 'sdhci-pci',
           '-drive', 'file=%s,format=raw,if=none,id=sd0' % (E / 'sd.raw'), '-device', 'sd-card,drive=sd0']
    for i, net in enumerate([
            'hubport,id=lan0,hubid=0', 'hubport,id=lan1,hubid=1',
            'user,id=mgmt,restrict=off,hostfwd=tcp:127.0.0.1:23023-10.0.2.15:23,'
            'hostfwd=tcp:127.0.0.1:22022-10.0.2.15:22']):
        cmd += ['-netdev', net, '-device',
                'virtio-net-pci,netdev=%s,mac=52:54:00:14:23:0%d,romfile=' % (['lan0', 'lan1', 'mgmt'][i], i)]
    (L / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')

    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    start = time.monotonic()

    def bye(signum, frame):
        raise SystemExit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, bye)
    reason = 'timeout'
    with (L / 'console.log').open('wb') as out, (L / 'qemu.stderr').open('wb') as err:
        vm = subprocess.Popen(cmd, stdin=fd, stdout=out, stderr=err)
        print('qemu pid', vm.pid, flush=True)
        try:
            while time.monotonic() - start < limit:
                if vm.poll() is not None:
                    reason = 'QEMU exited'
                    break
                if stop.exists():
                    reason = 'stop file'
                    break
                time.sleep(0.5)
        finally:
            if vm.poll() is None:
                vm.terminate()
                try:
                    vm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()
            (L / 'vm.json').write_text('{\n  "pid": %d,\n  "reason": "%s",\n  "elapsed_s": %.1f,\n'
                                      '  "qemu_returncode": %s\n}\n' % (
                                          vm.pid, reason, time.monotonic() - start, vm.returncode))
    print('done', reason, round(time.monotonic() - start, 1), flush=True)


if __name__ == '__main__':
    main()
