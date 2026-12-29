#!/usr/bin/env python3
"""Fetch Ubuntu (focal) binary packages listed in a Packages.xz index, verify SHA-256 and
unpack them into a guest rootfs directory.

usage: dl_pkg.py --index <Packages.xz> [--index ...] --out <download_dir> --rootfs <dir> pkg [pkg ...]
"""
import argparse, hashlib, lzma, os, subprocess, sys, urllib.request

MIRROR = 'http://mirrors.tuna.tsinghua.edu.cn/ubuntu/'

def load_index(paths):
    idx = {}
    for p in paths:
        with lzma.open(p, 'rt', encoding='utf-8', errors='replace') as f:
            for block in f.read().split('\n\n'):
                d = {}
                key = None
                for line in block.split('\n'):
                    if line.startswith(' ') or ':' not in line:
                        continue
                    key, val = line.split(':', 1)
                    d[key.strip()] = val.strip()
                if 'Package' in d:
                    name = d['Package']
                    # keep the last (=highest) version of each package
                    idx[name] = (d.get('Version', ''), d.get('Filename', ''), d.get('SHA256', ''))
    return idx

def vkey(v):
    out = []
    for part in v.replace(':', '.').replace('-', '.').split('.'):
        out.append((0, int(part)) if part.isdigit() else (1, part))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--index', action='append', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--rootfs', required=True)
    ap.add_argument('pkgs', nargs='+')
    a = ap.parse_args()
    idx = load_index(a.index)
    for spec in a.pkgs:
        if '=' in spec:
            name, ver = spec.split('=', 1)
            cands = [v for v in [idx.get(name)] if v and v[0] == ver]
        else:
            name, cands = spec, [idx.get(spec)]
        if not cands or not cands[0]:
            print('!! %s: not found in index' % name)
            continue
        version, fn, sha = cands[0]
        deb = os.path.join(a.out, os.path.basename(fn))
        if not os.path.exists(deb):
            urllib.request.urlretrieve(MIRROR + fn, deb)
        got = hashlib.sha256(open(deb, 'rb').read()).hexdigest()
        ok = (got == sha)
        print('%s %s %s sha256 %s' % (name, version, 'OK' if ok else 'MISMATCH', got))
        if not ok:
            sys.exit(1)
        subprocess.check_call(['dpkg-deb', '-x', deb, a.rootfs])

if __name__ == '__main__':
    main()
