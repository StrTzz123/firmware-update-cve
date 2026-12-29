#!/usr/bin/env python3
import http.client,ssl,datetime,sys,json,hashlib,subprocess,shlex
from pathlib import Path
d=Path('out')/sys.argv[1]
pid=int(Path('_work/qemu.pid').read_text().strip())
assert f'pid={pid},' in (d/'host-ss.txt').read_text()
assert b'B08-25-compat' in Path(f'/proc/{pid}/cmdline').read_bytes()
port=json.loads((d/'ports.json').read_text())['443']
assert b'../img/logo.png?v=1' in (d/'login.raw').read_bytes()
cmd=['curl','-q','--noproxy','*','--max-time','10','-ksSv','--http1.1','--connect-to',f'192.168.0.200:443:127.0.0.1:{port}',
     '-D',str(d/'logo.headers'),'-o',str(d/'logo.body'),'https://192.168.0.200/img/logo.png?v=1']
r=subprocess.run(cmd,capture_output=True)
(d/'logo.verbose').write_bytes(r.stderr)
(d/'logo.exit').write_text(str(r.returncode)+'\n')
(d/'logo.cmd').write_text(shlex.join(cmd)+'\n')
print('logo',r.returncode,(d/'logo.headers').read_text(),(d/'logo.body').stat().st_size)
# Independent HTTP client with default Python socket EOF behaviour for this isolated guest.
result={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'openssl':ssl.OPENSSL_VERSION,
        'python':sys.version,'loopback_port':port,'verify_certificate':False,'responses':[]}
for name,path in [('https','/'),('login','/login/login.cgi')]:
    c=http.client.HTTPSConnection('127.0.0.1',port,context=ssl._create_unverified_context(),timeout=10)
    c.request('GET',path,headers={'Host':'192.168.0.200','Connection':'close'})
    res=c.getresponse()
    b=res.read()
    c.close()
    raw=(d/(name+'.raw')).read_bytes().partition(b'\r\n\r\n')[2]
    (d/(name+'.python-body')).write_bytes(b)
    item={'path':path,'status':res.status,'location':res.getheader('Location'),'headers':res.getheaders(),
        'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'matches_curl_body':raw==b,
        'html_end':b.rstrip().lower().endswith(b'</html>')}
    result['responses'].append(item)
    print(name,item['status'],len(b),item['matches_curl_body'],item['html_end'])
(d/'http-client.json').write_text(json.dumps(result,indent=2)+'\n')

