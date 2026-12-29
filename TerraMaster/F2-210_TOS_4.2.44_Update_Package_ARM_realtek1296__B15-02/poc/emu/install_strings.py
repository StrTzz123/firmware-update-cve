#!/usr/bin/env python3
"""List Go packages / functions / strings of the UPX-unpacked TerraMaster `install` binary.
Input: memory image captured by l2_run.py while the unmodified installer ran under qemu-aarch64
(guest 0x110000-0x25c000: text+rodata of the Go 1.16.3 binary, UPX unpacked at run time).
usage: install_strings.py <install_unpacked.bin>"""
import re, sys, hashlib
img = open(sys.argv[1], 'rb').read()
print('unpacked image: %d bytes, sha256 %s' % (len(img), hashlib.sha256(img).hexdigest()))
strs = re.findall(rb'[\x20-\x7e]{4,}', img)
pk, fn = set(), set()
for s in strs:
    for m in re.finditer(rb'\b(crypto/[a-z0-9]+(?:/[a-z0-9]+)?|encoding/[a-z0-9]+|gopkg\.in/[A-Za-z0-9./]+|os/exec)\b', s):
        pk.add(m.group(1).decode())
    for m in re.finditer(rb'\bmain\.[A-Za-z0-9_.]+', s):
        fn.add(m.group(0).decode())
print('--- crypto/* packages linked into the installer:')
print('    ' + '  '.join(sorted(p for p in pk if p.startswith('crypto'))))
print('--- other packages: ' + '  '.join(sorted(p for p in pk if not p.startswith('crypto'))))
print('--- main.* symbols (%d):' % len(fn))
names = sorted(fn)
for i in range(0, len(names), 4):
    print('    ' + '  '.join(names[i:i + 4]))
print('--- packages that would be needed for signature checks:')
for pkgname in ('crypto/sha256', 'crypto/sha512', 'crypto/rsa', 'crypto/ecdsa', 'crypto/x509', 'golang.org/x/crypto'):
    print('    %-20s %s' % (pkgname, 'FOUND' if pkgname.encode() in img else 'not linked into the installer'))
goversion = re.search(rb'go1\.[0-9]+\.[0-9]+', img)
print('--- vendor source paths (built with %s):' % (goversion.group(0).decode() if goversion else '?'))
for s in sorted(set(x.decode() for x in strs if x.startswith(b'/work/qyl') or x.startswith(b'/work/go/go/src/crypto/'))):
    print('    ' + s)
helper = sorted(set(m.group(0).decode() for s in strs for m in re.finditer(rb'UpdateTools/apputil\.[A-Za-z0-9_.]+', s)))
print('--- helper functions (%s):' % '/work/qyl/pkgtools/update-tools/apputil/apputil.go')
for i in range(0, len(helper), 4):
    print('    ' + '  '.join(helper[i:i + 4]))
print('--- selected strings (vendor shell commands and paths used by the installer):')
for key in (b'[OK] update %s -> %s', b'[OK]: safe copy', b'[OK] linked', b'/etc/base/update', b'/usr/www/version',
            b'/low_version', b'kernel_version', b'check_list', b'stop_service_list', b'kill_list', b'remove_list',
            b'chattr -R -ai /etc', b'uname -r', b"uname -v | awk -F'#| ' '{print $2}'", b'/bin/up.sh',
            b'/tmp/databack/update.json', b'UpdateTools/apputil.Gethashfile'):
    hits = [s for s in strs if key in s]
    print('    %-40s %s' % (key.decode() + '  ->', ('FOUND' if hits else 'not found') ))
