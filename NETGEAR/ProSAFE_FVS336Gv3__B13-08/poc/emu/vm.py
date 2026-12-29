#!/usr/bin/env python3
"""Lab VM driver for B13-08 (NETGEAR FVS336Gv3 4.3.3-6).

Boots the vendor userland with the patched QEMU (build_qemu.sh) and the Debian Malta kernel,
and exposes the guest root shell of the second serial port (lab_start.sh) through a FIFO.

    vm.py <logdir> <fifo> &            # one VM at a time; writes <logdir>/{console.log,ttyS1.log,...}
    echo 'cat /proc/mtd' > <fifo>      # a line is executed in the guest; output -> <logdir>/ttyS1.log
    echo '@file /host/script.sh' > <fifo>   # upload a host text file as /lab/cmd.sh and run it
    echo '@quit' > <fifo>              # power off the VM

QEMU argv is recorded in <logdir>/argv.txt; console.log is the guest kernel/vendor console (ttyS0),
ttyS1.log the verbatim bytes of the lab command channel."""
import os, re, select, socket, subprocess, sys, time, pathlib, shlex
RD = pathlib.Path(__file__).resolve().parents[2]
EMU = RD/'_work'/'emu'
logdir = pathlib.Path(sys.argv[1]); fifo = sys.argv[2]
logdir.mkdir(parents=True, exist_ok=True)
if not os.path.exists(fifo): os.mkfifo(fifo)
socks = [socket.socket() for _ in range(3)]
for s in socks: s.bind(('127.0.0.1', 0))
ports = {p: s.getsockname()[1] for p, s in zip((80, 443), socks)}
ttyport = socks[2].getsockname()[1]
for s in socks: s.close()
fwd = ','.join('hostfwd=tcp:127.0.0.1:%d-10.0.2.15:%d' % (h, g) for g, h in ports.items())
args = [str(EMU/'qbuild/qemu-system-mips64'), '-L', '/usr/share/qemu', '-M', 'malta', '-cpu', 'MIPS64R2-generic', '-m', os.environ.get('LAB_RAM', '256'),
        '-smp', '1', '-accel', 'tcg', '-nodefaults', '-no-reboot', '-display', 'none', '-monitor', 'none',
        # (a UNIX socket path would exceed the 108-byte sun_path limit inside report_dir: loopback TCP instead)
        '-serial', 'file:' + str(logdir/'console.log'), '-serial', 'tcp:127.0.0.1:%d,server=on,wait=off' % ttyport,
        '-kernel', str(next((EMU/'boot').glob('vmlinux-*'))), '-initrd', str(EMU/'guest.cpio'),
        '-append', 'console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=0 loglevel=7',
        '-nic', 'user,model=pcnet,restrict=on,net=10.0.2.0/24,' + fwd, '-nic', 'user,model=pcnet,restrict=on,net=10.0.3.0/24',
        '-pidfile', str(logdir/'vm.pid')]
(logdir/'argv.txt').write_text(shlex.join(args) + '\n')
(logdir/'ports.json').write_text(str(ports) + '\n')
t0 = time.monotonic()
proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(logdir/'qemu.stderr', 'wb'))
ser = None
for _ in range(100):
    try:
        ser = socket.socket(socket.AF_INET, socket.SOCK_STREAM); ser.connect(('127.0.0.1', ttyport)); break
    except OSError:
        time.sleep(0.2)
tty = open(logdir/'ttyS1.log', 'ab', buffering=0)
buf = b''
def drain(t=0.3):
    global buf
    r, _, _ = select.select([ser], [], [], t)
    if r:
        d = ser.recv(65536)
        if d: tty.write(d); buf += d
def wait_for(pat, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if re.search(pat, buf): return True
        drain(0.5)
        if proc.poll() is not None: return False
    return False
seq = 0
def run(text, timeout=240):
    global buf, seq
    seq += 1
    lines = [l for l in text.split('\n')]
    assert all(len(l) < 900 for l in lines), 'line too long for the serial line discipline'
    if len(lines) > 1 or '\n' in text:
        ser.sendall(b"cat > /lab/cmd.sh <<'__LAB_EOF__'\n")
        for l in lines: ser.sendall(l.encode() + b'\n')
        ser.sendall(b"__LAB_EOF__\n")
        time.sleep(0.5); drain(0.5)
        cmd = 'sh /lab/cmd.sh'
    else:
        cmd = text
    tty.write(('\n[vm.py] $ ' + text + '\n').encode())
    buf = b''
    ser.sendall((cmd + '\n').encode())
    time.sleep(0.3); drain(0.3)
    ser.sendall(('echo "@@%d rc=$?"\n' % seq).encode())
    pat = (r'(?m)^@@%d rc=(\d+)' % seq).encode()
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        m = re.search(pat, buf)
        if m and buf[m.end():].strip().startswith(b'lab#'): break
        if re.search(pat, buf) and time.monotonic() > end - timeout + 1: pass
        drain(0.3)
        if proc.poll() is not None: break
    m = re.search(pat, buf)
    rc = int(m.group(1)) if m else None
    tty.write(('\n[vm.py] rc=%s\n' % rc).encode())
    return rc
ready = wait_for(rb'lab# ', 150)
tty.write(('\n[vm.py] guest shell %s after %.1fs; console markers: %s\n' % (
    'ready' if ready else 'NOT ready', time.monotonic() - t0,
    {k: (k.encode() in open(logdir/'console.log', 'rb').read()) for k in ('/sbin/rc complete', 'login:', 'Kernel panic')})).encode())
fd = os.open(fifo, os.O_RDWR)
while proc.poll() is None:
    r, _, _ = select.select([fd], [], [], 1.0)
    if not r: continue
    data = os.read(fd, 65536)
    for line in data.decode(errors='replace').split('\n'):
        line = line.strip()
        if not line: continue
        if line == '@quit':
            proc.terminate()
            try: proc.wait(10)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            break
        if line.startswith('@file '):
            run(open(line.split()[1]).read())
        else:
            run(line)
    drain(0.2)
if proc.poll() is None:
    proc.terminate()
    try: proc.wait(10)
    except subprocess.TimeoutExpired: proc.kill(); proc.wait()
(logdir/'qemu.exit').write_text('exit=%s after %.1fs\n' % (proc.returncode, time.monotonic() - t0))
