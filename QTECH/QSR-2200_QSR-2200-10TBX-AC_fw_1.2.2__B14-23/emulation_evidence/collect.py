"""Extract byte-for-byte serial sections and summarize the final guest socket sample."""
from pathlib import Path
import json,sys,re
root=Path(sys.argv[1])
b=(root/'console.log').read_bytes()
def section(a,z,name):
    if a in b and z in b.split(a,1)[1]:
        sub=b.split(a,1)[1].split(b'\n',1)[1].split(z,1)[0]
        (root/name).write_bytes(sub)
for i in range(1,4):
    section(f'=== LAB SOCKETS {i} ==='.encode(), f'=== LAB SOCKETS END {i} ==='.encode(), f'ss-{i}.txt')
section(b'=== LAB VENDOR ===',b'=== LAB VENDOR END ===','vendor-state.txt')
section(b'=== LAB DETAILS ===',b'=== LAB UNIX ===','guest-details.txt')
for m in re.finditer(rb'^==== /var/log/([a-zA-Z_./-]+) ====\r*\n',b,re.M):
    name=m[1].decode().replace('/','_')
    sub=re.split(rb'^===',b[m.end():],1,flags=re.M)[0]
    (root/('guest-'+name)).write_bytes(sub)
if (root/'netstat.txt').is_file():
    lines=(root/'netstat.txt').read_text().splitlines()
    entries=[]
    for line in lines:
        parts=line.split()
        if len(parts)<6 or parts[0] not in ('tcp','udp'):continue
        addr,port=parts[4].rsplit(':',1)
        match=re.search(r'\("([^"]+)",pid=(\d+)',line)
        entries.append(dict(proto=parts[0],state=parts[1],local_addr=addr,port=int(port),
                            process=match[1] if match else None,pid=int(match[2]) if match else None))
    r=json.loads((root/'vm.json').read_text())
    r['guest_sockets']=entries
    r['tcp_80_or_443_listening']=any(row['proto']=='tcp' and row['port'] in (80,443) for row in entries)
    r['loopback_forward_by_guest_port']=json.loads((root/'forwards.json').read_text())
    if (root/'probes.txt').exists():
        r['curl_exit_order_http_https']=[int(v) for v in re.findall(rb'^exit=(\d+)',(root/'probes.txt').read_bytes(),re.M)]
    (root/'observed.json').write_text(json.dumps(r,indent=2)+'\n')
