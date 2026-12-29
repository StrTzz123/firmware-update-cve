#!/usr/bin/env python3
"""Follow the same-origin Location from the root GET and save unmodified curl streams."""
import json,sys,subprocess as sp,shlex,re,datetime
from pathlib import Path
d=Path('out')/sys.argv[1]
port=json.loads((d/'ports.json').read_text())['443']
pid=int(Path('_work/qemu.pid').read_text().strip())
assert f'pid={pid},' in (d/'host-ss.txt').read_text()
assert b'B08-25-compat' in Path(f'/proc/{pid}/cmdline').read_bytes()
assert b'\r\nLocation: /login/login.cgi\r\n' in (d/'https.raw').read_bytes()
for label,url in [('login','/login/login.cgi'),('root-default','/')]:
    cmd=['curl','-q','-ksSvi','--http1.1','--noproxy','*','--max-time','15','--connect-timeout','5',
         '--connect-to',f'192.168.0.200:443:127.0.0.1:{port}','https://192.168.0.200'+url]
    t=datetime.datetime.now(datetime.timezone.utc).isoformat()
    r=sp.run(cmd,capture_output=True)
    (d/(label+'.raw')).write_bytes(r.stdout)
    (d/(label+'.verbose')).write_bytes(r.stderr)
    (d/(label+'.exit')).write_text(str(r.returncode)+'\n')
    with (d/'probes.txt').open('ab') as log:
        log.write(f'\n{t} {shlex.join(cmd)}\nexit={r.returncode}\n--- stderr ---\n'.encode()+r.stderr+b'\n--- stdout ---\n'+r.stdout+b'\n')
    print(label,r.returncode,len(r.stdout),r.stdout[:460],r.stdout[-100:],r.stderr[-160:])

