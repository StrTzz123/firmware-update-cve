#!/usr/bin/env python3
"""Read-only scan: does the TEG-3102WS device.key (by its base64 body / cert fingerprint)
show up uncompressed in other firmware files? Only top-level ZIP members are inflated;
nested compressed images (LZMA/squashfs/gzip) are NOT unpacked, so 'not found' is weak
evidence. Usage: python3 -I scan_key_reuse.py <device.key> <file> [<file> ...]"""
import hashlib, io, sys, zipfile

def main():
    key = b"".join(l.encode() for l in open(sys.argv[1]).read().splitlines() if "KEY" not in l)[:96]
    assert len(key) >= 96
    for path in sys.argv[2:]:
        raw = open(path, "rb").read()
        hits, members = [], []
        if key in raw:
            hits.append("<raw file>")
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
            for i in zf.infolist():
                members.append(i.filename)
                if i.file_size > 300_000_000:
                    continue
                if key in zf.read(i):
                    hits.append(i.filename)
        except zipfile.BadZipFile:
            pass
        print("%s  size=%d  zip_members=%d  key_hits=%s" % (path.rsplit("/", 1)[-1], len(raw), len(members), hits or "none"))

main()
