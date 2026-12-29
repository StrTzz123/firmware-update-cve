"""Read only QEMU output, without initiating network traffic."""
from pathlib import Path
import os,re,json,hashlib
out=Path(os.environ.get('OUT',Path.cwd()/'out'))
dest=out/'full'
text=(dest/'guest.log').read_text(errors='replace')
snapshots=re.findall(r'=== SNAPSHOT ===\n(.*?)=== END SNAPSHOT ===',text,re.S)
headers=['guest_uptime_s','pid1','lan_address','httpd_script','lighttpd_config','listeners']
rows=[]
for block in snapshots:
    net=block.split('=== NETSTAT ===\n',1)[1].split('=== END NETSTAT ===',1)[0]
    sockets=[]
    for s in net.splitlines():
        a=s.split()
        if len(a)>=6 and a[0] in ('tcp','udp','tcp6','udp6'):
            sockets.append(f'{a[0]} {a[3]} {a[-1]}')
    pid1=re.search(r'^\s*1\s+\S+\s+\d+\s+\S+\s+(.+)$',block,re.M)
    lan=re.search(r'^\s*inet ([0-9.]+/[0-9]+).*scope global br0$',block,re.M)
    rows.append([block.split()[0],pid1.group(1) if pid1 else '-',lan.group(1) if lan else '-',
                 str('{service_httpd.' in block or '/etc/init.d/service_httpd.sh' in block),str(bool(re.search(r'^-[^\n]+ /tmp/lighttpd.conf$',block,re.M))),
                 ' | '.join(sockets)])
(out/'timeline.tsv').write_text('\n'.join('\t'.join(row) for row in [headers]+rows)+'\n')
if snapshots:
    block=snapshots[-1]
    (out/'interfaces.txt').write_text(block.split('=== END NETSTAT ===\n')[1].split('=== PROCESS ===')[0])
    (out/'ps.txt').write_text(block.split('=== PROCESS ===\n')[1].split('=== STATE ===')[0])
reports={}
for f in sorted(dest.glob('*.raw')):
    b=f.read_bytes()
    head,sep,body=b.partition(b'\r\n\r\n')
    reports[f.name]={'status_line':head.split(b'\r\n')[0].decode('latin1'),'curl_output_bytes':len(b),
                     'curl_raw_transfer':f.name.startswith(('wire-','update-page')),
                     'after_headers_bytes':len(body) if sep else None,'after_headers_sha256':hashlib.sha256(body).hexdigest() if sep else None,
                     'stderr':f.with_suffix('.stderr').read_text(errors='replace')}
summary={'mode':'ARM virt, firmware init, renamed LAN NIC','guest':'192.168.1.1','host':'127.0.0.1',
         'guest_to_host':json.loads((dest/'ports.json').read_text()),'complete_snapshots':len(rows),
         'last_complete_snapshot':dict(zip(headers,rows[-1])) if rows else None,'curl':reports}
(out/'full.json').write_text(json.dumps(summary,indent=2)+'\n')

