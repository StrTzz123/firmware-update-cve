#!/usr/bin/env python3
"""Read-only scan of the (Codex-downloaded) base SRM tar archives for small-update handling."""
import sys, tarfile, re
pat = re.compile(rb'smallUpd@te|smallupd@ter|CriticalUpdateVersion|smallupdate|DSM-Security|_gpgorigin')
L = sys.argv[1]
for arc in ['hda1.tar', 'us.tar', 'db.tar']:
    with tarfile.open(L + '/' + arc, mode='r:') as t:
        for m in t:
            if 'smallup' in m.name.lower() or 'gpg' in m.name.lower() and m.isfile():
                print('NAME-HIT', arc, m.name, m.size)
            if not m.isfile() or m.size > 8 * 1024 * 1024:
                continue
            data = t.extractfile(m).read()
            hits = {}
            for key in [b'smallUpd@te', b'smallupd@ter', b'CriticalUpdateVersion', b'smallupdate', b'DSM-Security', b'_gpgorigin']:
                n = data.count(key)
                if n:
                    hits[key.decode()] = n
            if hits:
                print('HIT', arc, m.name, m.size, hits, flush=True)
                if b'\0' not in data[:4096]:
                    for i, line in enumerate(data.split(b'\n')):
                        if pat.search(line):
                            print('   %d: %s' % (i + 1, line[:220].decode('utf-8', 'replace')))
