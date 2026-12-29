#!/usr/bin/env python3
"""B06-16 Level-2 (qemu-user) check of the vendor image gate usr/sbin/verify_image.

Builds a forged image (uImage-header-sized blob whose only meaningful content is the ih_name
string at offset 0x20, followed by junk) and runs the unmodified vendor verifier on it.
usage: l2_verify_image.py <rootfs> <vendor_img> <work_dir> <log_file>
"""
import hashlib, os, random, shlex, struct, subprocess, sys
from pathlib import Path

rootfs, vendor, work, log = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
work.mkdir(parents=True, exist_ok=True)
random.seed(0xB0616)
junk = bytes(random.getrandbits(8) for _ in range(4096))


def forge(name):
    # legacy uImage header (64 bytes): ih_magic, ih_hcrc, ih_time, ih_size, ih_load, ih_ep, ih_dcrc, ih_os..ih_type..ih_arch..ih_comp (5 bytes), ih_name[32]
    hdr = struct.pack('>IIIIIIIBBBB', 0, 0xDEADBEEF, 0, len(junk), 0, 0, 0xBADC0DE5, 0, 0, 0, 0) + b'\0' * 3
    hdr = hdr.ljust(0x20, b'\0')[:0x20] + name.encode()[:31].ljust(0x20, b'\0')   # ih_name[32], NUL-terminated
    assert len(hdr) == 0x40
    p = work / ('forged_' + hashlib.md5(name.encode()).hexdigest()[:6] + '.bin')
    p.write_bytes(hdr + junk)
    return p


cases = [(vendor, 'MT7621', 'vendor image, platform string taken from lib/upgrade/platform.sh:6'),
         (forge('FORGED-B0616 MT7621 MT7628'), 'MT7621', 'forged image vs MT7621'),
         (forge('FORGED-B0616 MT7621 MT7628'), 'MT7628', 'the same forged image vs MT7628'),
         (forge('FORGED-B0616 OTHER-PLATFORM'), 'MT7621', 'forged image whose name lacks the platform string')]
# every line below is the real argv of the invocation (cwd = work dir, paths relative to it)
base = rootfs.parent
out = ['\n# cwd: %s' % base, '# vendor binary: rootfs/usr/sbin/verify_image  sha256 %s' % hashlib.sha256((rootfs / 'usr/sbin/verify_image').read_bytes()).hexdigest(),
       '# forged image: 64-byte blob (ih_magic = 0, ih_name at +0x20) followed by 4096 junk bytes', '']
for path, plat, title in cases:
    argv = ['qemu-mipsel', '-L', 'rootfs', '-E', 'PATH=/no-such-dir', 'rootfs/usr/sbin/verify_image',
            os.path.relpath(path, base), plat]
    r = subprocess.run(argv, capture_output=True, timeout=120, cwd=base)
    so = r.stdout.decode('utf-8', 'replace').strip()
    se = r.stderr.decode('utf-8', 'replace').strip()
    out.append('# %s' % title)
    out.append('$ ' + shlex.join(argv))
    for line in so.splitlines():
        out.append(line)
    if se:
        out.append('[stderr] ' + se)
    out.append('[exit code] %d   (0 = accepted as a platform image, 1 = rejected)' % r.returncode)
    out.append('')
log.write_text('\n'.join(out))
print('\n'.join(out))
