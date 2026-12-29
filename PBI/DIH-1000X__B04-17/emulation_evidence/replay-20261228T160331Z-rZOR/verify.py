#!/usr/bin/env python3
from pathlib import Path
import hashlib, json, re, sys
out = Path('out')
info=json.loads((out/'vm.json').read_text())
def check(condition, text):
    print(('PASS ' if condition else 'FAIL ')+text)
    if not condition:
        raise SystemExit(1)
check(hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()==(out/'sample.sha256').read_text().split()[0], 'sample.fw SHA-256 unchanged')
check(info['serial_ready'] and info['poweroff_marker'] and info['exit_code']==0 and not info.get('host_stop'), 'VM reached snapshot and powered down')
console=(out/'console.log').read_bytes().replace(b'\r',b'')
check(b'6000V.sql imported\ntable_count\n13\nguest db config rc=0' in console, 'disposable DB initialized, 13 tables')
cat=(out/'catalina.log').read_text(errors='replace')
check("Root WebApplicationContext: initialization completed" in cat and "FrameworkServlet '6000V': initialization completed" in cat and "SEVERE:" not in cat,'Spring 6000V context and servlet initialized')
check('127.0.0.1:'+str(info['host_port']) in (out/'ss-host.txt').read_text(), 'loopback forward confirmed by ss')
def listeners(name):
    rows=[r.split() for r in (out/name).read_text().splitlines() if 'LISTEN' in r]
    return {r[3]:r[-1] for r in rows}
before=listeners('netstat.txt')
after=listeners('netstat-after.txt')
expected={'0.0.0.0:80':'java','127.0.0.1:8005':'java','127.0.0.1:3306':'mysqld','0.0.0.0:1935':'srs','0.0.0.0:9000':'srs','0.0.0.0:65530':'srs',':::9100':'rtsp',':::9101':'rtsp'}
check(all(before.get(addr,'').endswith('/'+proc) and before[addr]==after.get(addr) for addr,proc in expected.items()),'listeners and PIDs stable: '+str(before))
def http(label,status):
    result=next(p for p in info['probes'] if p['file']==label+'.http')
    data=(out/result['file']).read_bytes()
    headers,body=data.split(b'\r\n\r\n',1)
    check(result['rc']==0 and result['bytes']==len(data) and headers.startswith(b'HTTP/1.1 '+str(status).encode()+b' '),f"{label} GET {result['path']} HTTP {status}, {len(body)} body bytes")
    length=re.search(rb'(?im)^Content-Length: (\d+)',headers)
    if length: check(int(length[1])==len(body),label+' Content-Length')
    return headers,body
for prefix in ['root','welcome','root-later']:
    head,_=http(prefix,302)
    check(b'jsp/user/login.jsp' in head,'redirect points to login JSP')
head,body=http('login',200)
check(b'text/html' in head and b'id="loginForm"' in body and b'<html' in body and b'<%@' not in body,'login HTML rendered')
head,body=http('css',200)
original=Path('_work/rootfs/usr/tomcat/webapps/6000V/css/base.css').read_bytes()
check(body==original,'CSS is identical to firmware, SHA-256 '+hashlib.sha256(body).hexdigest())
check(b'reboot: Power down' in console,'guest kernel confirmed power down')
