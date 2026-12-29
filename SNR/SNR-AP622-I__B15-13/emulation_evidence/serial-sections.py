"""Copy exact serial byte ranges without decoding escape sequences or CRLF."""
from pathlib import Path
import sys
t=Path(sys.argv[1])
g=(t/'guest.log').read_bytes()
for name,a,b in [
    ('boot-logread.log',b'[lab] boot logread',b'[lab] end boot logread'),
    ('dmesg.log',b'[lab] dmesg',b'[lab] end dmesg'),
    ('logread.log',b'[lab] collecting logread',b'[lab] done'),
    ('factory-lan.txt',b'[lab] factory LAN',b'[lab] dmesg')]:
    if a in g and b in g:
        start=g.index(b'\n',g.index(a))+1
        end=g.index(b,start)
        (t/name).write_bytes(g[start:end])
