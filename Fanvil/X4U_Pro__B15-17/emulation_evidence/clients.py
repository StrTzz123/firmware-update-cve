#!/usr/bin/env python3
"""GET the public landing page with three client variants and its linked assets."""
from pathlib import Path
import json, re, shlex, subprocess, sys
port=int(sys.argv[1])
dest=Path(sys.argv[2])
tag=sys.argv[3]
http=dest/'http'
http.mkdir(exist_ok=True)
checks=[]
def get(label,path,flags):
    cmd=['curl','-q','--noproxy','*','--max-time','5']+flags+['-siS','http://127.0.0.1:%d%s'%(port,path)]
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    stem=tag+label
    for ext,data in [('http',r.stdout),('stderr',r.stderr),('exit',('%d\n'%r.returncode).encode())]:
        (http/(stem+'.'+ext)).write_bytes(data)
    with (dest/(tag+'compat_probes.txt')).open('ab') as f:
        f.write(b'$ '+shlex.join(cmd).encode()+b'\n'+r.stdout+b'\n'+r.stderr+b'\n[exit %d]\n\n'%r.returncode)
    head,_,body=r.stdout.partition(b'\r\n\r\n')
    status=head.split(b'\r\n')[0][:128].decode('latin1')
    checks.append(dict(request=path,client=label,exit=r.returncode,status=status,
                      body_bytes=len(body),login_page=b'<title>Login</title>' in body and b'</html>' in body))
    print(checks[-1],flush=True)
    return body
close=['-H','Connection: close']
(dest/(tag+'compat_probes.txt')).write_bytes(b'')
get('http10','/',['--http1.0']+close)
page=get('http11close','/',['--http1.1']+close)
get('default','/',[])
if tag:
    for name in ['style.css','comm.js','xmlUtil.js','cookieUtil.js']:
        match=re.search(rb'(?:href|src)="('+re.escape(name.encode())+rb'(?:\?v=\d+)?)"',page)
        if match: get(name,'/'+match[1].decode(),['--http1.1']+close)
(dest/(tag+'compat_summary.json')).write_text(json.dumps(checks,indent=2)+'\n')
