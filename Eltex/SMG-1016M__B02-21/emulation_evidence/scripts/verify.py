#!/usr/bin/env python3
"""Check the captured evidence offline, without sending any network requests."""
import hashlib,json,os,tarfile
from pathlib import Path
O=Path(os.environ['O'])
W=Path(os.environ['W'])
B=Path(os.environ['B'])
result=json.loads((O/'results.json').read_text())
def digest(value): return hashlib.sha256(value).hexdigest()
def show(label,ok): print('[OK]' if ok else '[CHECK]',label)
show('sample.fw SHA-256 unchanged',digest((B/'sample.fw').read_bytes())==result['sample_sha256'])
with tarfile.open(W/'parts/fs/webs.tar.gz') as t:
    expected={'/usr/bin/smg/webspp':digest((W/'parts/fs/webspp').read_bytes()),
              '/home/web/index.html':digest(t.extractfile('./web/index.html').read())}
for key in ['arm_virt_with_switch','arm_virt_without_switch']:
    record=result[key]
    print(key)
    d=O/record['log_dir']
    show('firmware init and runlevel 3',record['init_is_firmware'] and record['runlevel_3'])
    show('cfgmngr and Webs started',record['config_ready'] and record['web_started'])
    show('installed webspp and /home/web/index.html match application tar',record['guest_file_checksums']==expected)
    for port in [80,443]:
        show(f'guest webspp TCP {port}', any('/webspp' in line and line.split()[3].endswith(':'+str(port)) for line in record['guest_netstat']))
    ss=(d/'host-ss.txt').read_text() if (d/'host-ss.txt').exists() else ''
    ports=list(record['forward'].get('guest_to_host_tcp',{}).values())
    show('host ss contains both loopback forwards',len(ports)==2 and all(f'127.0.0.1:{p} ' in ss for p in ports))
    show('all individual curl byte streams in probes.txt',bool(record['probes']) and all((d/p['file']).read_bytes() in (d/'probes.txt').read_bytes() for p in record['probes']))
    print('guest uptimes (s)',record['guest_uptimes_s'])
    for p in record['probes']:
        print(p['time'],p['file'],p['status_line'],p['location'] or '-',p['bytes'],'bytes, curl exit',p['curl_exit'])
show('original inittab led to switch reset',result['arm_virt_with_switch']['switch_restart'] and result['arm_virt_with_switch']['reboot'])
r=result['arm_virt_without_switch']
show('second VM passed first reboot time and was stopped by the host',max(r['guest_uptimes_s'] or [0])>76.18 and not r['reboot'] and r['host_stopped_vm'])
login=[p for p in r['probes'] if p['file'].endswith('-login.raw')]
roots=[p for p in r['probes'] if not p['file'].endswith('-login.raw')]
show('3 HTTP + 3 HTTPS redirects to /login',len(roots)==6 and all('302' in (p['status_line'] or '') and (p['location'] or '').endswith('/login') for p in roots))
show('3 HTTP + 3 HTTPS login responses, all 200',len(login)==6 and all('200' in (p['status_line'] or '') for p in login))
bodies=[(O/p['file']).read_bytes().partition(b'\r\n\r\n')[2] for p in login]
show('login bodies identical across all requests',len(set(bodies))==1 and bool(bodies))
show('HTML title and closing tag present',bool(bodies) and all(b'<title>Login</title>' in b and b.rstrip().endswith(b'</html>') for b in bodies))
if bodies: print('first login body bytes',len(bodies[0]),'sha256',digest(bodies[0]))
print('HTTPS curl errors are recorded independently from status lines and body checks.')
