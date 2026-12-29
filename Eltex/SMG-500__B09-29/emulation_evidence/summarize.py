#!/usr/bin/env python3
"""Keep captures intact and build an index from observed results."""
from pathlib import Path
import re, os, json, shutil
O=Path(os.environ["O"])
def write_json(f, obj):
    f.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n')
if not (O/'boot.json').is_file():
    log=(O/'boot.log').read_text(errors='replace').strip().splitlines()
    write_json(O/'boot.json', {
      'source':'summarize.py (derived from boot.log and boot.exit; helper did not write JSON)',
      'outcome':'HelperException' if any('Traceback' in s for s in log) else 'NoHelperJson',
      'exit':int((O/'boot.exit').read_text()), 'error':log[-1] if log else None,
      'host_port':None, 'probes':[], 'raw_log':'boot.log'})
summary={'source':'summarize.py', 'arch':'aarch64', 'kernel':'image/smg500_kernel',
         'helper':'boot.json', 'trials':{}}
for trial in ['emmc','observed','localweb']:
    d=O/trial
    console=(d/'console.log').read_bytes()
    raw=(d/'observations.log').read_bytes()
    # Select original byte ranges between delimiters emitted by the guest.
    for name,begin,end in [('netstat.txt',b'=== netstat -lntup ===',b'=== end-netstat ==='),
                           ('guest-http.txt',b'=== guest GET / via',b'=== end guest GET ===')]:
        chunks=re.findall(re.escape(begin)+rb'.*?'+re.escape(end)+rb'\r*\n',raw,re.S)
        if chunks: (d/name).write_bytes(b''.join(chunks))
    port=int((d/'host_port').read_text())
    data={'guest_root_mounted':b'VFS: Mounted root (ext2' in console,
          'guest_webspp':b'/webspp' in raw and b':::80 ' in raw,
          'guest_get_status':re.findall(r'^HTTP/[^\r\n]+',raw.decode(errors='replace'),re.M),
          'guest_http_rule_added':b'=== lab HTTP rule active' in raw,
          'guest_http_rule_removed':b'=== lab HTTP rule removed' in raw,
          'host_port':port, 'forward':f'127.0.0.1:{port} -> 192.168.1.2:80',
          'exit':int((d/'qemu.exit').read_text()), 'probes':[]}
    successful=[]
    for f in sorted(d.glob('curl-*.http')):
        resp=f.read_bytes()
        rc=int(f.with_suffix('.exit').read_text())
        status=resp.splitlines()[0].decode('latin1') if resp else None
        item={'request':'GET /', 'exit':rc, 'status':status, 'bytes':len(resp), 'file':str(f.relative_to(O))}
        if rc==0 and resp.startswith(b'HTTP/'):
            successful.append(f)
            item['headers']=resp.split(b'\r\n\r\n')[0].decode('latin1')
        data['probes'].append(item)
    summary['trials'][trial]=data
    if trial=='localweb':
        for name in ['console.log','observations.log','netstat.txt','ss-host.txt','guest-http.txt']:
            if (d/name).is_file(): shutil.copyfile(d/name,O/name)
        if successful:
            shutil.copyfile(successful[0],O/'probes.txt')
            summary['probes.txt']=str(successful[0].relative_to(O))
        elif list(d.glob('curl-*.log')):
            (O/'probes.txt').write_bytes(b'\n'.join(p.read_bytes() for p in sorted(d.glob('curl-*.log'))))
            summary['probes.txt']='localweb/curl-*.log (no successful response)'
write_json(O/'qemu.json',summary)

