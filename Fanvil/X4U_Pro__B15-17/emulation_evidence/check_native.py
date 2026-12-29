#!/usr/bin/env python3
"""Summarize original console snapshots without removing interleaved console text."""
import os, re, gzip, hashlib, json
from pathlib import Path
base = Path.home()/'lab_runs/B15-17'
out = Path(os.environ.get('B15_RESULTS',base/'out'))/'native'
assets = base/'_work/part3/romfs/html_simp'
with (out/'listeners.txt').open('wb') as fp:
    for phase in ('early','stock','final'):
        state=out/('state_'+phase+'.txt')
        net=out/('netstat_'+phase+'.txt')
        if not (state.exists() and net.exists()): continue
        fp.write(phase.encode()+b' uptime & idle seconds: '+state.read_bytes().splitlines()[0]+b'\n')
        for line in net.read_bytes().splitlines(keepends=True):
            if line.startswith((b'tcp ',b'udp ',b'Active Internet',b'Proto ')):
                fp.write(line)
        fp.write(b'\n')
for phase in ['mid_','end_']:
    doc=out/(phase+'compat_summary.json')
    if not doc.is_file(): continue
    for entry in json.loads(doc.read_text()):
        name=entry['client']
        wire=(out/'http'/(phase+name+'.http')).read_bytes()
        h,_,b=wire.partition(b'\r\n\r\n')
        print(phase+name,'status=',entry['status'],'curl=',entry['exit'],'bytes=',len(b), end=' ')
        if entry['request']=='/':
            print('login_form=',b'<title>Login</title>' in b,'ends_with_html=',b.rstrip().endswith(b'</html>'))
        else:
            src=(assets/(name+'.gz')).read_bytes()
            match=b==src
            print('matches_gz=',match,'uncompressed=',len(gzip.decompress(b)) if match else 'unchecked','sha256=',hashlib.sha256(b).hexdigest())
