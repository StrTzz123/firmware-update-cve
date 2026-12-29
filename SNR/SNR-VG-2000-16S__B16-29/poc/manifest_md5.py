#!/usr/bin/env python3
"""manifest_md5.py <dir with the 41 package members and `package`> [--plain]

Re-computes the MD5 values of the XML manifest the way the vendor code does
(load_get_file_md5, firmware 0x1462ae: aos_get_calc_hash_str(buf, size + 1, ...) = MD5 over the
file bytes FOLLOWED BY THE TERMINATING NUL) and compares them with the `md5` attributes.
With --plain the digest is computed over the file bytes only (what a standard `md5sum` gives).
"""
import hashlib, pathlib, re, sys

root = pathlib.Path(sys.argv[1])
plain = '--plain' in sys.argv
xml = (root / 'package').read_text(errors='replace')
ok = bad = 0
for m in re.finditer(r'<param name="([^"]+)" value="([^"]+)" ver="([^"]+)" md5="([^"]+)"', xml):
    name, want = m.group(1), m.group(4).lower()
    raw = (root / name).read_bytes()
    got = hashlib.md5(raw if plain else raw + b'\0').hexdigest()
    ok += got == want
    bad += got != want
    if got != want or '--all' in sys.argv:
        print('%-28s manifest=%s computed=%s' % (name, want, got))
print('%s: %d of %d manifest values match' % ('md5(file)' if plain else 'md5(file + NUL)', ok, ok + bad))
