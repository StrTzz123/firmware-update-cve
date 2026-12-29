#!/usr/bin/env python3
"""Extract verbatim excerpts for the two emulation screenshots from the final run's logs.
usage: mk_emu_text.py <emu_dir> <out_dir>   (writes emu_guest.txt and emu_http.txt)"""
import re, sys
from pathlib import Path
emu, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(exist_ok=True)
con = emu.joinpath('console.log').read_bytes().replace(b'\r', b'').decode('latin1').splitlines()
first = lambda pred, d='<not found>': next((l for l in con if pred(l)), d)


def between(a, b):
    i = next(k for k, l in enumerate(con) if re.search(a, l))
    j = next(k for k in range(i + 1, len(con)) if re.search(b, con[k]))
    return con[i + 1:j]


g = ['# qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512  (kernel vmlinuz-6.1.0-50-armmp; vendor SquashFS as initramfs)',
     '# serial console of the emulated VigorAP 918R v1.4.9, verbatim excerpts ("..." = lines omitted)', '...',
     first(lambda l: l.startswith('[B12] guest /data mount rc=')),
     first(lambda l: 'ubi0:data' in l and l.rstrip().endswith('/data')), '...',
     first(lambda l: l.startswith('goahead: Create default certificate.')), '...']
for i, l in enumerate(con):
    if l.startswith('[B12] tick '):
        blk = con[i:i + 60]
        if any('0.0.0.0:80 ' in x and 'LISTEN' in x for x in blk):
            g.append(l)
            g += [x for x in blk[1:60] if x.startswith('  br0 addr:') or x.startswith('  goahead wchan=')]
            g += [x.rstrip() for x in blk[1:60] if ('0.0.0.0:80 ' in x or '0.0.0.0:443 ' in x) and 'LISTEN' in x]
            break
g += ['...', '[B12] begin nvram      # guest command:  echo "$key=$(nvram_get $key)"   (vendor tool)']
g += between(r'^\[B12\] begin nvram', r'^\[B12\] end nvram')
g += ['[B12] end nvram', '...']
g += between(r'^\[B12\] begin state', r'^\[B12\] end state')
g += ['...', first(lambda l: l.startswith('[B12] REBOOT INTERCEPTED')),
      first(lambda l: 'caller[1]' in l and 'reboot' in l), first(lambda l: 'caller[2]' in l and 'dray_fwup' in l)]
out.joinpath('emu_guest.txt').write_text('\n'.join(g) + '\n')

pl = emu.joinpath('poc_log_final.txt').read_text(errors='replace').splitlines()
h = []
body = None
for l in pl:
    l = l.rstrip()
    if l.startswith('### ') or l.startswith('> '):
        body = None
    if l.startswith('### '):
        h.append('')
        h.append(l)
        continue
    if l.startswith('# target'):
        h.append(l)
        continue
    if l.startswith('<--- body ---'):
        body = 'full'
        continue
    if l.startswith('<--- body:'):
        body = 'trim'
        continue
    if l.startswith('<--- end of body'):
        body = None
        continue
    if body == 'full':
        if '<title>' in l:
            h.append('< | ' + l.strip())
        continue
    if body == 'trim':
        if l.startswith('< | <title>') or 'action="/cgi-bin/upload.cgi"' in l or 'name="filename"' in l:
            h.append(l)
        continue
    if l.startswith('> User-Agent: Mozilla'):
        continue
    if l.startswith('> Accept:') or l.startswith('< Content-Type') or l.startswith('< Location: /' ) and False:
        continue
    if l.startswith('< Set-Cookie:'):
        h.append(re.sub(r'[\x00-\x1f]', lambda m: '\\x%02x' % ord(m.group(0)), l))
        continue
    if l.startswith(('> ', '< HTTP', '< Location')):
        h.append(re.sub(r'[\x00-\x1f]', lambda m: '\\x%02x' % ord(m.group(0)), l))
h.insert(1, '# HTTP transcript of the PoC driver (verbatim request/response header lines; control bytes shown as \\xNN; response bodies mostly omitted)')
out.joinpath('emu_http.txt').write_text('\n'.join(h) + '\n')
print('guest lines', len(g), '| http lines', len(h))
