"""Compare both HTTP bodies with the unpacked landing page before cleanup."""
import json, re, os
from pathlib import Path
out, w = (Path(os.environ[k]) for k in ('OUT','W'))
text = (out/'console.log').read_text(errors='replace')
boot = json.loads((out/'boot.json').read_text()) if (out/'boot.json').exists() else {}
summary = {'initial_outcome': boot.get('outcome'), 'initial_host_port':boot.get('host_port'),
           'custom_full_system':json.loads((out/'forwards.json').read_text())}
vm = summary['custom_full_system']
vm['guest_times_seconds'] = {label:float(when) for label,when in re.findall(r'=== BEGIN STATUS (\S+) ===\n([0-9.]+)',text)}
vm['rcS_returned'] = '=== END STATUS ready ===' in text and '/bin/touch /tmp/rc-finished' in text
vm['init_pid1'] = bool(re.search(r'^\s*1\s.* /sbin/init$',(out/'ps.txt').read_text(),re.M))
vm['netstat_listeners'] = [line.strip() for line in (out/'netstat.txt').read_text().splitlines() if line.startswith(('tcp','udp'))]
vm['http'] = {}
checks = [vm['rcS_returned'],vm['init_pid1'],'=== END STATUS final ===' in text]
for proto in ('http','https'):
    for tag,path in [('root','/'),('apps','/apps/')]:
        name=proto+'-'+tag
        raw=(out/'http'/(name+'.response')).read_bytes()
        head,sep,body=raw.partition(b'\r\n\r\n')
        status=head.split(b'\r\n')[0].decode('latin1')
        entry={'status':status,'curl_output_bytes':len(raw)}
        if tag=='root':
            entry['identical_to_www_index_html']=body==(w/'rootfs/www/index.html').read_bytes()
            checks += [bool(sep),' 200 ' in status,entry['identical_to_www_index_html']]
        else:
            entry['challenge']=next((s.decode('latin1') for s in head.split(b'\r\n') if s.lower().startswith(b'www-authenticate:')),None)
            checks += [bool(sep),' 401 ' in status,bool(entry['challenge'])]
        vm['http'][proto+' '+path]=entry
vm['expected_observations_confirmed']=all(checks)
(out/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
raise SystemExit(0 if all(checks) else 1)
