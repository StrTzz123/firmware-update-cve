#!/usr/bin/env python3
"""Print poc/static_evidence.txt: annotated disassembly of the firmware code that uses ca/ca.key.

Usage: python3 -I make_static_evidence.py <image.bin>
image.bin is the decoded container entry "image.z" (see unpack_phon01mimg.py).  The listing itself comes from
dis_annot.py; only the '## ' headers, the '...' elision markers and the last section are authored text.
"""
import os, subprocess, sys
from pathlib import Path

img = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
py = sys.executable
BASE = 0x80004000
out = []


def dis(va, va_end, grep=None):
    r = subprocess.run([py, '-I', str(here / 'dis_annot.py'), str(img), '%x' % (va - BASE), '%x' % (va_end - BASE)],
                       capture_output=True, text=True, check=True).stdout.splitlines()
    if grep:
        r = [l for l in r if any(k in l for k in grep)]
    out.extend(l.rstrip() for l in r)


out += [
    '# B12-22 -- static evidence for the device-side use of the shipped CA key',
    '# image.bin = container entry "image.z" (header @0x1784DB, LZMA1 props+stream [0x178537,0x3AC013))',
    '#            -> 8,745,712 bytes, sha256 aff91c3b7a504540cec3160b0d0e26b3cc4c53a92862585e493ce8e49c542d40',
    '#            VxWorks 5.5.1, MIPS32 big-endian, linked at VA 0x80004000 (VA = file offset + 0x80004000)',
    '# listing produced with poc/dis_annot.py (capstone linear disassembly; \'-> "..."\' = string at the',
    '# address formed by lui/addiu).  Function names are the author\'s labels, not symbols.',
    '',
    '## (A) boot: sub_800a0790 -- extract /romfs/etc.tar.gz (ca/ca.crt, ca/ca.key, defTrustCert/*) into /sflash/etc',
    '##     (called from boot init: 0x8007C0D0  jal 0x800a0790 -- seen executed in the QEMU trace)',
]
dis(0x800a0790, 0x800a07b4)
out += [
    '',
    '## (B) sub_800a64b0 -- called "certManager" in the report (boot init: 0x8007C0D8  jal 0x800a64b0 -- executed in QEMU)',
    '##     sub_800a0538(dir, suffix, out, size): opendir(dir) + readdir(); first entry whose name ends in <suffix>,',
    '##     returned as "%s/%s".  The caller then only checks strlen(path) != 0.',
]
dis(0x800a6524, 0x800a654c)
out.append('        ... (CA certificate found; default device certificate present and verifies -> return) ...')
dis(0x800a6594, 0x800a65bc)
out.append('        ...')
dis(0x800a6648, 0x800a6660)
out += [
    '',
    '## (C) sub_800a66b0 -- certGenerate(key_path = s3, crt_path = s2, NULL, out_path = s1, [sp+0x10] = s0)',
]
dis(0x800a6724, 0x800a6730)
out.append('        ...')
dis(0x800a6834, 0x800a6878)
out.append('        ... (new key pair and certificate request) ...')
dis(0x800a68cc, 0x800a68dc)
out.append('        ...')
dis(0x800a6dfc, 0x800a6e90, grep=('; -> "', '0x80523638'))
out.append('        ...')
dis(0x800a7344, 0x800a7390, grep=('jal', '; -> "'))
out += [
    '',
    '## callees, identified from their code (no symbol table in the image)',
    '0x803006e8 opendir(name):   open(name, 0, 0) -> fstat -> S_IFDIR (0x4000) check -> calloc(1, 1) -> dd_fd / dd_loc',
    '0x8030064c readdir(dir):    ioctl(dd_fd, 0x25 = FIOGETDIR, dir); returns &dd_dirent.dd_name or NULL',
    '0x803ff250 suffix test:     strcmp(name + strlen(name) - strlen(suffix), suffix)',
    '0x802fdc7c strlen',
    '0x80523638 X509_NAME_add_entry_by_txt-like: (name, attribute, MBSTRING_ASC 0x1001, value, -1, -1, 0)',
]
sys.stdout.write('\n'.join(out) + '\n')
