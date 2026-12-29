#!/usr/bin/env python3
"""Dump the structure (nodes/properties) of a U-Boot FIT image. Usage: fit_parse.py <kernel-file>"""
import os, struct, sys

data = (sys.stdin.buffer.read() if sys.argv[1] == '-' else open(sys.argv[1], 'rb').read())
magic, totalsize, off_struct, off_strings, off_mem, ver, lastcomp, bootcpu, strlen = struct.unpack('>IIIIIIIII', data[:36])
print('FIT magic %08x total %d struct@%d strings@%d' % (magic, totalsize, off_struct, off_strings))
data = data[:totalsize]
strs = data[off_strings:off_strings + strlen]
p = off_struct; depth = 0; out = []
while p < len(data):
    tok, = struct.unpack('>I', data[p:p + 4]); p += 4
    if tok == 1:
        e = data.index(b'\0', p); name = data[p:e].decode(); p = (e + 1 + 3) & ~3
        out.append('  ' * depth + name + ' {'); depth += 1
    elif tok == 2:
        depth -= 1; out.append('  ' * depth + '};')
    elif tok == 3:
        ln, no = struct.unpack('>II', data[p:p + 8]); p += 8
        val = data[p:p + ln]; p = (p + ln + 3) & ~3
        s = strs[no:strs.index(b'\0', no)].decode()
        show = ('algo', 'kernel', 'fdt', 'rootfs', 'description', 'arch', 'type', 'compression', 'os', 'compatible', 'timestamp', 'version')
        if s in show:
            v = val.rstrip(b'\0').decode('latin1')
        else:
            v = '<%d bytes>' % ln
        out.append('  ' * depth + '%s = %s;' % (s, v))
    elif tok == 4:
        pass
    elif tok == 9:
        break
print('\n'.join(out))
print('signature-related byte strings anywhere in the FIT blob:',
      [s.decode() for s in (b'signature', b'rsa', b'key-name-hint', b'sign-value', b'openwrt,fit') if s in data])
