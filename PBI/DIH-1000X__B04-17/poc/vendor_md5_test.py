#!/usr/bin/env python3
"""Try to reproduce the vendor 'md5' entry of the genuine package with plain schemes
(read-only on _work/payload). usage: python3 -I vendor_md5_test.py <payload_dir>"""
import hashlib
import sys
from pathlib import Path

p = Path(sys.argv[1])
want = (p / 'md5').read_text().strip()
names = [x.name for x in p.iterdir() if x.is_file() and x.name not in ('md5', 'version.conf')]
data = {n: (p / n).read_bytes() for n in names}
print('vendor md5 entry:', want)
print('hashed candidates (%d):' % len(names), sorted(names))


def h(order):
    m = hashlib.md5()
    for n in order:
        m.update(data[n])
    return m.hexdigest()


container = ['jdk.sh', 'pbi_app_daemon.sh', 'upgrade.sh', 'jdk.tar.xz', 'optimize-network.sh', 'mserver.sh',
             'mserver.tar.xz', 'sdk.sh', 'mserver-rtsp.sh', 'mserver-rtsp.tar.xz', 'sdk.tar.xz', 'tomcat.tar.xz',
             '6000V.tar.xz']
schemes = {
    'container order': container,
    'sorted (C locale)': sorted(names),
    'sorted (case-insensitive)': sorted(names, key=str.lower),
    'reverse sorted': sorted(names, reverse=True),
}
for label, order in schemes.items():
    got = h(order)
    print('%-26s %s %s' % (label, got, 'MATCH' if got == want else ''))
m = hashlib.md5()
for n in sorted(names):
    m.update(data[n])
# other ideas: hash of per-file md5 hexes, md5 of whole file / header-stripped container
whole = (p.parent.parent / 'emu' / '_work' / 'payload' / 'md5')
m2 = hashlib.md5()
for n in sorted(names):
    m2.update(hashlib.md5(data[n]).hexdigest().encode())
print('%-26s %s %s' % ('md5 of sorted per-file md5', m2.hexdigest(), 'MATCH' if m2.hexdigest() == want else ''))
