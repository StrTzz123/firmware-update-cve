#!/usr/bin/env python3
"""Embed the crafted system package into the guest-side PoC C command script.

usage: make_web_cmd.py <poc_syspkt.tgz> <out_cmd.sh>
The resulting script is dropped into runs/<run>/queue/ of the lab run (ns_run.sh / fake_cloud.py);
the guest hook executes it and posts its output back to runs/<run>/reports/."""
import base64
import hashlib
import sys
from pathlib import Path

pkg, out = Path(sys.argv[1]), Path(sys.argv[2])
tpl = Path(__file__).with_name('web_poc_cmd.sh').read_text()
b64 = base64.b64encode(pkg.read_bytes()).decode()
b64 = '\n'.join(b64[i:i + 76] for i in range(0, len(b64), 76))
assert tpl.count('\n__B64__\n') == 1
out.write_text(tpl.replace('\n__B64__\n', '\n' + b64 + '\n'))
print(f'{out}: {out.stat().st_size} bytes, package md5={hashlib.md5(pkg.read_bytes()).hexdigest()}')
