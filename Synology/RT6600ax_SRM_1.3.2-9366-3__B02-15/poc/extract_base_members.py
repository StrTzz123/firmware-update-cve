#!/usr/bin/env python3
"""Read-only: extract selected members of the base SRM archives (Codex-downloaded) into out_dir.

usage: extract_members.py <lab_work_dir> <out_dir> <want-regex-file>
"""
import sys, tarfile, re, os
L = sys.argv[1]
out = sys.argv[2]
want = re.compile(open(sys.argv[3]).read().strip())
for arc in ['us.tar', 'db.tar', 'hda1.tar']:
    with tarfile.open(L + '/' + arc, mode='r:') as t:
        for m in t:
            n = m.name.lstrip('./')
            if want.search(n) and m.isfile():
                dst = os.path.join(out, arc.split('.')[0], n)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, 'wb') as f:
                    f.write(t.extractfile(m).read())
                print('EXTRACTED', arc, n, m.size, flush=True)
