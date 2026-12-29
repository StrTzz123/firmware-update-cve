#!/usr/bin/env python3
"""B10-04 full-system PoC run: one QEMU VM (qemu-system-mipsel, Malta), bounded in time.

    python3 -I poc_launch.py <upload|live> [--archive <dir>]

The vendor rootfs is packed unmodified as an initramfs (as in the Codex base lab,
emulation_evidence/README_run.md).  Only extra /lab files and the /bin/switch shim are added; the
vendor daemons run with LD_PRELOAD=/lab/labdev.so (NVRAM/GPIO/watchdog model from the Codex lab +
stand-in MTD ioctls + /proc/mtd redirection + reboot() interception), see devices_poc.c.
After the vendor GoAhead answers on the host-forwarded port the driver sends the unauthenticated
upgrade requests from the host (poc/http_poc.py) and records every request/response, both serial
ports and the guest observer output under _work/lab/out/poc-<mode>-<time>/ (archived with --archive).
"""
import argparse, json, os, re, shlex, shutil, signal, socket, stat, subprocess as sp, sys, time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # <report_dir>/poc
import http_poc                                             # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('mode', choices=['upload', 'live'])
ap.add_argument('--archive', help='directory that receives the records of this run')
ap.add_argument('--settle', type=int, default=16, help='seconds to wait after the final status')
a = ap.parse_args()
mode, settle = a.mode, a.settle

LAB = Path(__file__).resolve().parents[2] / '_work' / 'lab'
W, ROOT, PACK, O = LAB / 'b4', LAB / 'b4' / 'rootfs', LAB / 'b4' / 'pack', LAB / 'out'
SRC = Path(__file__).resolve().parent
KERN = Path.home() / 'datasets/kernels'
exp = json.loads((PACK / 'expected.json').read_text())
D = O / ('poc-%s-%s' % (mode, time.strftime('%Y%m%d-%H%M%S')))
D.mkdir(parents=True)
ip = '192.168.1.239'                      # factory default lan_ipaddr of this firmware

# ---------------------------------------------------------------- initramfs = vendor rootfs + /lab
watch_args = [str(60 + settle + 150), '--frm', str(exp['pack_len']),
              '--expect', '/dev/mtd/1,%d,%s' % (exp['kernel_len'], exp['kernel_md5']),
              '--expect', '/dev/mtd/2,%d,%s' % (exp['rootfs_len'], exp['rootfs_md5'])]
extra = {'lab/observe': SRC / 'observe', 'lab/netinit': W / 'netinit', 'lab/labdev.so': W / 'labdev.so',
         'lab/nv-0': ROOT / 'etc_ro/Wireless/RT2860AP/RT2860_default_esndt',
         'bin/switch': SRC / 'switch', 'lab/switch': ROOT / 'bin/switch',
         'lab/watch': W / 'watch', 'lab/proc_mtd': SRC / 'proc_mtd'}
for mod in ('mii.ko', 'pcnet32.ko'):
    extra['lab/' + mod] = KERN / 'malta_419_modules' / mod
if mode == 'live':                        # the attacker's HTTP server runs inside the guest (restrict=on)
    watch_args += ['--serve', '/lab/www:192.168.1.239:8080']
    for n in ('forged_ok.bin', 'forged_bad.bin'):
        extra['lab/www/' + n] = PACK / n
early = W / ('early-%s.sh' % mode)
early.write_text(f'''#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export HOME=/
cd /
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/mtd
echo "[lab] Malta interface setup"
/lab/netinit
ifconfig lo 127.0.0.1 up
ifconfig eth2 {ip} netmask 255.255.255.0 up
: > /dev/mtd/0
: > /dev/mtd/1
: > /dev/mtd/2
echo "[lab] stand-in flash /dev/mtd/0..2 (empty regular files, ioctls emulated by labdev.so); /proc/mtd is served from /lab/proc_mtd"
cat /lab/proc_mtd
/lab/observe </dev/null >/dev/ttyS1 2>&1 &
/lab/watch {' '.join(watch_args)} </dev/null >/dev/ttyS1 2>&1 &
touch /dev/watchdog /dev/nvram /dev/gpio
echo "[lab] GPIO/NVRAM/watchdog model, config from RT2860_default_esndt; export LD_PRELOAD=/lab/labdev.so"
export LD_PRELOAD=/lab/labdev.so
exec /sbin/init
''')
extra['lab/early'] = early

archive = W / ('guest-%s.cpio' % mode)
with archive.open('wb') as f:
    ino = 0

    def align():
        f.write(bytes((-f.tell()) % 4))

    def add(name, mode_, body=b'', dev=(0, 0)):
        global ino
        ino += 1
        n = name.encode() + b'\0'
        f.write(b'070701' + b''.join(b'%08x' % i for i in [ino, mode_, 0, 0, 1, 0, len(body), 0, 0, *dev, len(n), 0]))
        f.write(n)
        align()
        f.write(body)
        align()

    for path in sorted(ROOT.rglob('*')):
        key = path.relative_to(ROOT).as_posix()
        if key in extra:
            continue
        m = path.lstat().st_mode
        data = os.readlink(path).encode() if stat.S_ISLNK(m) else path.read_bytes() if stat.S_ISREG(m) else b''
        add(key, m, data)
    add('dev/console', stat.S_IFCHR | 0o600, dev=(5, 1))
    add('dev/null', stat.S_IFCHR | 0o666, dev=(1, 3))
    add('lab', stat.S_IFDIR | 0o755)
    add('lab/www', stat.S_IFDIR | 0o755)
    for n, p in extra.items():
        add(n, stat.S_IFREG | 0o755, p.read_bytes())
    add('TRAILER!!!', 0)
    f.write(bytes(-f.tell() % 512))

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
cmd = ['/usr/bin/qemu-system-mipsel', '-name', 'B10-04-poc-' + mode, '-M', 'malta', '-cpu', '24Kf', '-accel', 'tcg',
       '-m', '256M', '-nodefaults', '-display', 'none', '-monitor', 'none', '-no-reboot',
       '-serial', 'file:' + str(D / 'console.log'), '-serial', 'file:' + str(D / 'guest.log'),
       '-kernel', str(KERN / 'vmlinux-4.19.0-21-4kc-malta'), '-initrd', str(archive),
       '-append', 'console=ttyS0,115200 rdinit=/lab/early loglevel=7 panic=-1',
       '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,'
                  'hostfwd=tcp:127.0.0.1:%d-%s:81' % (port, ip),
       '-device', 'pcnet,netdev=lan,mac=52:54:00:10:04:01']
(D / 'qemu.argv').write_text(shlex.join(cmd) + '\n')


def mine():
    r = sp.run(['pgrep', '-a', 'qemu-system'], capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if 'B10-04-poc' in x]


assert not mine(), 'a B10-04 PoC VM is already running'
transcript = (D / 'transcript.txt').open('w')


def rec(text):
    for line in text.rstrip('\n').split('\n'):
        s = '[%s] %s' % (time.strftime('%H:%M:%S'), line)
        print(s[:200], flush=True)
        transcript.write(s + '\n')
    transcript.flush()


def rawlog(text):
    for line in text.rstrip('\n').split('\n'):
        transcript.write(line + '\n')
        print(line[:200], flush=True)
    transcript.flush()


def wait_ready(limit=180):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        # User-Agent is always sent: without it the vendor's websSecurityHandler dereferences a NULL
        # wp->userAgent (strstr(NULL,"CamViewer") at goahead:0x41d540) and the web server crashes.
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=10)
            s.settimeout(10)
            s.sendall(('GET / HTTP/1.1\r\nHost: %s\r\nUser-Agent: poc\r\nConnection: close\r\n\r\n' % ip).encode())
            out = b''
            while len(out) < 300000:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
            s.close()
        except OSError:
            out = b''
        if out.startswith(b'HTTP/'):
            rec('\n### vendor GoAhead is answering after %.0f s' % (time.monotonic() - t0))
            return True
        time.sleep(2)
    rec('!!! vendor web server never answered')
    return False


meta = dict(mode=mode, start=time.strftime('%Y-%m-%dT%H:%M:%S%z'), host_port=port, guest='%s:81' % ip,
            expected=exp, steps=[])


def stop(*_):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGHUP, stop)
with (D / 'stderr.log').open('wb') as err:
    p = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=err, stderr=err)
    meta['pid'] = p.pid
    try:
        rec('QEMU: ' + shlex.join(cmd).replace(str(Path.home()), '~'))
        if wait_ready():
            t = http_poc.Target(ip, port, log=rawlog, connect='127.0.0.1')   # loopback only; http_poc stamps its lines
            assert t.connect == '127.0.0.1'
            u = 'http://%s:8080/' % ip
            if mode == 'upload':
                st = http_poc.run_upload(t, (PACK / 'forged_ok.bin').read_bytes(), (PACK / 'forged_bad.bin').read_bytes())
            else:
                st = http_poc.run_live(t, u + 'forged_ok.bin', u + 'forged_bad.bin')
            meta['final_status'] = st[:2]
            rec('\n### final upg_status=%s upg_msg=%r; waiting %d s for the guest observer (flash hashes, reboot)' % (st[0], st[1], settle))
            time.sleep(settle)
            meta['steps'] = t.steps
    except KeyboardInterrupt:
        rec('[driver] interrupted')
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        transcript.close()
        meta['qemu_exit'] = p.returncode
        meta['end'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
        meta['remaining_b10_poc_vms'] = mine()

# ---------------------------------------------------------------- guest-side records
guest = (D / 'guest.log').read_bytes().decode('latin1').replace('\r', '')
obs = [l for l in guest.split('\n') if l.startswith('[watch]') or l.startswith('[lab]')]
(D / 'observer.log').write_text('\n'.join(obs) + '\n')
cons = (D / 'console.log').read_bytes().decode('latin1').replace('\r', '')
keys = ('Packfile CRC', 'File len', 'upgrade', 'Upgrade', 'Invalid', 'sys_frm', 'Reboot', 'reboot', 'mtd', 'webs:')
(D / 'vendor-console-excerpt.log').write_text(
    '\n'.join('[vendor console] ' + l for l in cons.split('\n') if any(k in l for k in keys)) + '\n')

with (D / 'transcript.txt').open('a') as tr:
    def tail(text):
        for line in text.rstrip('\n').split('\n'):
            tr.write(line + '\n')
            print(line[:200], flush=True)
        tr.flush()

    tail('\n### guest-side observation (second serial port; lab observer and device model)')
    for l in obs:
        if l.startswith('[lab] mtd ioctl') and 'MEMERASE' in l:
            continue                                     # keep the list short: erase calls are summarised below
        tail(l)
    nerase = {}
    for l in obs:
        m = re.search(r'MEMERASE\s+(\S+)', l)
        if m:
            nerase[m.group(1)] = nerase.get(m.group(1), 0) + 1
    tail('[lab] MEMERASE calls: ' + ', '.join('%s x%d' % (k, v) for k, v in nerase.items()) +
         ' (expected Kernel %d + RootFS %d erase blocks for forged_ok.bin)' % (exp['kernel_blocks'], exp['rootfs_blocks']))
    tail('\n### vendor console (stdout/stderr of the vendor daemons, first serial port)')
    tail((D / 'vendor-console-excerpt.log').read_text())

verify = [l for l in obs if ' VERIFY ' in l]
meta['verify'] = verify
meta['flash_matches_forged_pack'] = len(verify) == 2 and all(' MATCH (re-checked' in l for l in verify)
meta['reboot_calls'] = [l for l in obs if 'reboot(' in l]
(D / 'run.json').write_text(json.dumps(meta, indent=1) + '\n')
print('\nRESULT mode=%s final_status=%s verify=%s remaining_vms=%s' % (
    mode, meta.get('final_status'), [' MATCH' if ' MATCH ' in l else ' MISMATCH' for l in verify], mine()), flush=True)

if a.archive:
    A = Path(a.archive)
    A.mkdir(parents=True, exist_ok=True)
    for n in ('transcript.txt', 'run.json', 'qemu.argv', 'console.log', 'guest.log', 'observer.log',
              'vendor-console-excerpt.log', 'stderr.log'):
        shutil.copy2(D / n, A / n)
    shutil.copy2(early, A / 'lab-early.sh')
    print('archived to %s' % A, flush=True)
