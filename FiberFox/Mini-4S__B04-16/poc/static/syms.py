import sys
from elftools.elf.elffile import ELFFile
f = ELFFile(open(sys.argv[1], 'rb'))
pat = sys.argv[2] if len(sys.argv) > 2 else None
for sec in f.iter_sections():
    if sec.header['sh_type'] in ('SHT_SYMTAB', 'SHT_DYNSYM'):
        print('== section', sec.name, sec.header['sh_type'], 'count', sec.num_symbols())
        rows = []
        for s in sec.iter_symbols():
            st = s['st_info']['type']
            if st not in ('STT_FUNC', 'STT_OBJECT'): continue
            name = s.name
            if not name or s['st_value'] == 0: continue
            if pat and not any(p.lower() in name.lower() for p in pat.split(',')): continue
            rows.append((s['st_value'], '%-8s 0x%06x size=%-6d %-6s bind=%-10s %s' % (sec.name, s['st_value'], s['st_size'], st[4:], s['st_info']['bind'][4:], name)))
        for _, r in sorted(rows): print(r)
