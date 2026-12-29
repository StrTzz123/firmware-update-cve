#!/usr/bin/env python3
"""B08-07 PoC - build everything from the vendor ZIP (stdlib + keystone + pyelftools, no unsquashfs/binwalk).

Usage: python3 -I build.py <LNR300_SERIES_FIRMWARE_4CH_8CH_V2.2.7.zip> <work dir>
Produces under <work dir>:
  digicap.dav            extracted container
  files/                 the 23 table entries of the container
  rootfs/fs/             Minix-V1 rootfs + unpacked app/web/dvrCmd archives (= what start.sh assembles)
  l2/images/*.dav        orig.dav, forged.dav, tampered_stale_sum.dav, badmagic.dav, baddevdes.dav
  l2/hicore_stub         scratch copy of hicore with main() replaced by the test stub (see make_harness.py)
  l2/jail/lib/           vendor uClibc libraries for the bubblewrap jail
"""
import hashlib, shutil, subprocess as sp, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(*args):
    print('+', ' '.join(map(str, args)))
    sp.run([sys.executable, '-I'] + list(map(str, args)), check=True)


def main():
    zipp, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    run(HERE / 'dav.py', zipp, work)
    run(HERE / 'rootfs.py', work / 'files', work / 'rootfs')
    (work / 'l2/images').mkdir(parents=True, exist_ok=True)
    (work / 'l2/jail/lib').mkdir(parents=True, exist_ok=True)
    run(HERE / 'forge.py', HERE, work / 'digicap.dav', work / 'l2/images')
    run(HERE / 'make_harness.py', work / 'rootfs/fs/home/app/hicore', work / 'l2/hicore_stub')
    for lib in (work / 'rootfs/fs/lib').iterdir():
        shutil.copy2(lib, work / 'l2/jail/lib' / lib.name)
    print('vendor hicore sha256:', hashlib.sha256((work / 'rootfs/fs/home/app/hicore').read_bytes()).hexdigest())
    print('done:', work)


if __name__ == '__main__':
    main()
