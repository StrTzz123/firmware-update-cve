#!/usr/bin/env python3
"""B15-02 Level-2 PoC driver: vendor aarch64 binaries under qemu-aarch64 user mode,
inside a bubblewrap jail whose / is a private copy of the TOS 4.2.44 rootfs.

usage: l2_run.py <_work> <step>     step = sanity | hash | install | after
Everything printed by this script is real program output.
"""
import os, sys, time, subprocess, hashlib, glob

W = os.path.abspath(sys.argv[1])
STEP = sys.argv[2]
J = os.path.join(W, 'l2', 'jail')
LIBC = '/usr/lib/x86_64-linux-gnu/libc.so.6'
LOADER = '/lib64/ld-linux-x86-64.so.2'

BASE = ['bwrap', '--die-with-parent', '--new-session', '--bind', J, '/',
        '--ro-bind', '/proc', '/proc', '--dev', '/dev',
        '--ro-bind', '/usr/bin/qemu-aarch64', '/usr/bin/qemu-aarch64',
        '--ro-bind', '/bin/dash', '/bin/dashlog',
        '--ro-bind', LIBC, '/lab/hostlib/libc.so.6',
        '--ro-bind', LIBC, '/lib/x86_64-linux-gnu/libc.so.6',
        '--ro-bind', LOADER, '/lib64/ld-linux-x86-64.so.2',
        '--unshare-net', '--chdir', '/',
        '--setenv', 'PATH', '/lab/bb:/lab/bin',
        '--setenv', 'LD_LIBRARY_PATH', '/lab/hostlib']


def sh(cmd, timeout=None):
    p = subprocess.run(BASE + cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, cwd=W)
    return p.returncode, p.stdout


def Q(*a):
    return ['/usr/bin/qemu-aarch64'] + list(a)


if STEP == 'sanity':
    rc, out = sh(['/bin/sh', '-c', 'echo jail-ok uid=$(id -u 2>/dev/null); ls /etc/base/update'])
    print(out.decode('latin1'))
    rc, out = sh(Q('/bin/busybox', 'sh', '-c', 'echo busybox-ok; uname -m; ls /lab/img'))
    print(out.decode('latin1'))
    sys.exit(0)

if STEP == 'hash':
    # The vendor's own code: lib/upgrade/platform.sh run by the vendor's busybox sh.
    script = r'''
. /lib/upgrade/platform.sh            # vendor code, unmodified
v() { echo "$*"; }
for f in /tmp/firmware_1g.img /lab/img/fw_tampered.img /lab/img/fw_tampered_rehash.img; do
	s=$(stat -c%s "$f")
	cp "$f" /tmp/firmware.img     # as platform_check_image does: stage the image, then verify
	platform_hash_verification /tmp/firmware.img 0 "$s" 2>/dev/null; rc=$?
	echo "platform_hash_verification /tmp/firmware.img 0 $s -> rc=$rc   (staged copy of $f)"
	[ -e /tmp/firmware.img ] && echo "    staged image kept" || echo "    staged image deleted by vendor code (rm \$IMAGEPATH)"
done
echo "--- per-partition granularity (platform_check_burn_image: kernel = offset 448*4096, size 1920*4096)"
for f in /lab/img/fw_tampered.img /lab/img/fw_tampered_rehash.img; do
	platform_hash_verification "$f" $((448*4096)) $((1920*4096)) 2>/dev/null; rc=$?
	echo "platform_hash_verification $f $((448*4096)) $((1920*4096)) -> rc=$rc"
done
echo "--- content that passed the check: bytes at offset 1867776 of fw_tampered_rehash.img"
dd if=/lab/img/fw_tampered_rehash.img bs=1 skip=1867776 count=10 2>/dev/null; echo
echo "--- vendor tools used"
head -n1 /proc/version >/dev/null; sha256sum /bin/busybox | cut -c1-16
'''
    p = subprocess.run(BASE + Q('/bin/busybox', 'sh', '-c', script), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=W)
    print(p.stdout.decode('latin1'), end='')

if STEP == 'install':
    log = open(os.path.join(W, 'l2', 'install.out'), 'wb')
    p = subprocess.Popen(BASE + Q('/etc/base/update/install'), stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, cwd=W)
    # UPX unpacks itself at run time: poll /proc/<pid>/maps while the installer runs and
    # copy every executable anonymous mapping (>= 1 MB) plus its read-only data neighbour.
    # UPX unpacks itself at run time: while the installer runs, poll /proc/<pid>/maps of the
    # qemu process (a child of this script) and copy the anonymous guest mappings below 4 GiB.
    t0 = time.time()
    regions = {}
    seen = None
    while time.time() - t0 < 600:
        if seen is None:
            for pid in os.listdir('/proc'):
                if not pid.isdigit():
                    continue
                try:
                    exe = os.readlink('/proc/%s/exe' % pid)
                    cmd = open('/proc/%s/cmdline' % pid, 'rb').read().split(b'\0')
                except OSError:
                    continue
                if exe.endswith('qemu-aarch64') and b'/etc/base/update/install' in cmd:
                    seen = int(pid)
            if seen is None:
                time.sleep(0.02)
                continue
            print('qemu pid', seen, 'seen after %.1fs' % (time.time() - t0))
        try:
            maps = open('/proc/%d/maps' % seen).read().splitlines()
            mem = open('/proc/%d/mem' % seen, 'rb', 0)
        except OSError:
            break
        for line in maps:
            parts = line.split(None, 5)
            a_, b_ = (int(x, 16) for x in parts[0].split('-'))
            path = parts[5] if len(parts) == 6 else ''
            if path or a_ >= 0x100000000 or b_ - a_ > 64 << 20:
                continue
            key = (a_, b_, parts[1])
            try:
                mem.seek(a_)
                data = mem.read(b_ - a_)
            except OSError:
                continue
            if len(data) == b_ - a_:
                regions[key] = data
        mem.close()
        if p.poll() is not None:
            break
        if time.time() - t0 > 45 and p.poll() is None:
            break                      # image fully unpacked long ago; the run itself continues
        time.sleep(0.02)
    D = os.path.join(W, 'l2', 'dump')
    os.makedirs(D, exist_ok=True)
    for (a_, b_, perms), data in regions.items():
        open(os.path.join(D, '%016x-%s-anon.bin' % (a_, perms)), 'wb').write(data)
    open(os.path.join(D, 'maps.txt'), 'w').write('\n'.join(maps) + '\n')
    print('memory regions captured while the installer ran: %d (%d bytes)' % (len(regions), sum(map(len, regions.values()))))
    # text+rodata [0x110000,0x203000) and data [0x210000,0x25c000) of the unpacked Go binary
    def region(lo, hi):
        for perms in ('rw-p', 'r--p'):
            if (lo, hi, perms) in regions:
                return regions[(lo, hi, perms)]
        return b''
    img = region(0x110000, 0x203000) + region(0x210000, 0x25c000)
    open(os.path.join(W, 'l2', 'install_unpacked.bin'), 'wb').write(img)
    print('unpacked installer image written: %d bytes (0x110000-0x25c000)' % len(img))
    rc = p.wait()
    log.close()
    print('install exit code', rc)

if STEP == 'after':
    # post-install state of the jail (planted file, boot link, staged image, planted start())
    p = subprocess.run(BASE + ['/bin/dashlog', '/lab/after2.sh'], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=W)
    print(p.stdout.decode('latin1'), end='')
