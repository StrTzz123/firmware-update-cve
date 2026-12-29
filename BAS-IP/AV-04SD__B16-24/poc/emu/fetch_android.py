#!/usr/bin/env python3
"""Download Google's Android API-19 (armeabi-v7a) emulator system image with
parallel HTTP range requests (a single connection is too slow from this host)
and verify the SHA-1 published in the SDK repository XML.

usage: python3 -I fetch_android.py <dest_dir>
"""
import concurrent.futures, hashlib, pathlib, subprocess, sys

base = pathlib.Path(sys.argv[1]).resolve()
url = "https://dl.google.com/android/repository/sys-img/android/armeabi-v7a-19_r05.zip"
size = 159871567
chunk = 5_000_000
parts = base / "chunks"
parts.mkdir(parents=True, exist_ok=True)


def part(i):
    f = parts / ("%03d" % i)
    lo = i * chunk
    hi = min(size, lo + chunk)
    for _ in range(5):
        start = lo + (f.stat().st_size if f.exists() else 0)
        if start == hi:
            break
        if start > hi:
            f.unlink()
            start = lo
        subprocess.run(["curl", "-q", "-fsSL", "--connect-timeout", "15", "--max-time", "110",
                        "--max-filesize", str(hi - start), "-r", f"{start}-{hi - 1}", url],
                       stdout=f.open("ab"))
    assert f.stat().st_size == hi - lo, f
    print(f, "OK", flush=True)
    return f


with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    chunks = list(ex.map(part, range((size + chunk - 1) // chunk)))
zpath = base / "android19.zip"
with zpath.open("wb") as out:
    for f in chunks:
        out.write(f.read_bytes())
digest = hashlib.sha1(zpath.read_bytes()).hexdigest()
print("sha1", digest)
assert digest == "d1a5fd4f2e1c013c3d3d9bfe7e9db908c3ed56fa"
print("Android API19 armv7a r05 checksum OK")
