from pathlib import Path
import json,re,shutil
out=Path('out')
for directory in ('full','extended','stock-init'):
    d=out/directory
    if not (d/'guest.log').is_file(): continue
    txt=(d/'guest.log').read_text(errors='replace')
    snaps=re.findall(r'=== SNAPSHOT (\d+) ===\n(.*?)=== END SNAPSHOT ===',txt,re.S)
    with (d/'timeline.tsv').open('w') as f:
        print('sample','guest_uptime_s','rc_script_in_ps','rc_last_marker','IPv4','TCP_LISTEN','UDP_bound','lighttpd_in_ps',sep='\t',file=f)
        for number,chunk in snaps:
            secs=chunk.split()[0]
            ps=chunk.split('=== PROCESSES ===\n')[-1].split('=== END PROCESSES ===')[0]
            services=sorted(set(re.findall(r'/etc/rc.d/(S[\w.-]+)',ps)))
            ips=re.findall(r'inet addr:([\d.]+)',chunk)
            net=chunk.split('=== NETSTAT ===\n')[-1].split('=== END NETSTAT ===')[0]
            tcp=set();udp=set()
            for row in net.splitlines():
                c=row.split()
                if len(c)<5:continue
                if c[0].startswith('tcp') and 'LISTEN' in row:tcp.add(c[3].split(':')[-1])
                if c[0].startswith('udp'):udp.add(c[3].split(':')[-1])
            print(number,secs,','.join(services) or '-','END RC SEQUENCE' in chunk,','.join(ips) or '-',','.join(sorted(tcp,key=int)) or '-',','.join(sorted(udp,key=int)) or '-',bool(re.search(r'/usr/sbin/lighttpd\b',ps)),sep='\t',file=f)
    with (d/'requests.tsv').open('w') as f:
        print('capture','bytes','status','location','curl_stderr',sep='\t',file=f)
        for raw in sorted(d.glob('*.http')):
            b=raw.read_bytes()
            headers=b.split(b'\r\n\r\n',1)[0].decode('latin1').splitlines()
            status=headers[0] if headers else '-'
            location=next((h[9:].strip() for h in headers if h.lower().startswith('location:')),'-')
            print(raw.name,len(b),status,location,raw.with_suffix('.stderr').read_text().strip() or '-',file=f,sep='\t')
    with (d/'http-checks.txt').open('w') as checks:
        for raw in sorted(d.glob('*.http')):
            b=raw.read_bytes()
            if not b: continue
            head,split,body=b.partition(b'\r\n\r\n')
            length=re.search(rb'(?im)^content-length:\s*(\d+)',head)
            print(raw.name,head.split(b'\r\n')[0].decode('latin1'), 'body_bytes',len(body),
                  'content_length_ok', len(body)==int(length[1]) if length else 'not provided',file=checks)
            if '-index.http' in raw.name:
                idx=Path('_work/rootfs/www/index.html')
                if idx.is_file():print('  matches firmware /www/index.html:',idx.read_bytes()==body,file=checks)
                print('  meta refresh to /cgi-bin/luci:',b'URL=/cgi-bin/luci' in body,file=checks)
            if '-luci.http' in raw.name:
                print('  EWS377APv3 title:',b'<title>EWS377APv3</title>' in body,
                      'login form:',b'<form ' in body.lower() and b'type="password"' in body.lower(),
                      'version 3.9.3.2:', b'3.9.3.2' in body,file=checks)
for name in ('http-checks.txt','console.log','netstat.txt','probes.txt','host-ss.txt','host-ss-after.txt','timeline.tsv','requests.tsv'):
    p=out/'stock-init'/name
    if p.is_file():shutil.copyfile(p,out/name)
if (out/'boot.json').is_file():
    b=json.loads((out/'boot.json').read_text())
    for pr in b.get('probes',[]):
        if 'resp_head' in pr and len(pr['resp_head'].encode('latin1'))==pr['resp_bytes']:
            (out/'probe-tool.http').write_bytes(pr['resp_head'].encode('latin1'))
