"""Preserve the most recent *complete* samples, including native UART line endings."""
from pathlib import Path
import re, sys
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path('out')
b=(base/'guest.log').read_bytes()
def sections(tag):
    return list(re.finditer(rb'(?m)^@@'+tag.encode()+rb'\r*\n(.*?)^@@END\r*\n',b,flags=re.S))
info=[]
for tag,name in [('IFACE','network.txt'),('NETSTAT','netstat.txt'),('INIT','init.log'),('DMESG','dmesg.log'),('PROC','processes.txt'),('WEBLOG','web-log.txt')]:
    all_matches=sections(tag)
    if not all_matches: continue
    item=all_matches[-1]
    (base/name).write_bytes(item[1])
    i=re.findall(rb'@@TIME (\d+)\r*\n([0-9.]+)',b[:item.start()])
    if i:
        n,ts=i[-1]
        info.append(f'{name}: sample={n.decode()} guest_uptime_s={ts.decode()} bytes={item.start(1)}..{item.end(1)-1}')
(base/'samples.txt').write_text('\n'.join(info)+'\n')
