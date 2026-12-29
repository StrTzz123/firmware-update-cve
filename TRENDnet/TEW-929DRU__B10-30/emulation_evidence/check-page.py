"""Check the unmodified, public landing page and two relative links in the returned HTML."""
import hashlib,json,os,subprocess,shlex
from pathlib import Path
from html.parser import HTMLParser
run=Path(os.environ['O'])/'verified'
www=Path(os.environ['W'])/'rootfs/www'
ports=(run/'ports.txt').read_text().split()
class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths=set()
        self.login=False
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='form' and d.get('id')=='sysauth' and d.get('action')=='/cgi-bin/luci': self.login=True
        if tag=='link': self.paths.add(d.get('href'))
        if tag=='script': self.paths.add(d.get('src'))
out={}
for proto,port in zip(['http','https'],ports):
    p=Page()
    folder=run/'web'
    root=(folder/(proto+'-root.http')).read_bytes().partition(b'\r\n\r\n')[2]
    d=out[proto]={'index_matches_rootfs': root==(www/'index.html').read_bytes()}
    lu=folder/(proto+'-luci.http')
    if not lu.is_file(): continue
    raw=lu.read_bytes()
    p.feed(raw.partition(b'\r\n\r\n')[2].decode('utf8','replace'))
    d['sysauth_login_form']=p.login
    for path in ['/luci-static/TEW929DRU/css/style.css','/luci-static/resources/xhr.js']:
        if path not in p.paths: continue
        cmd=['curl','-q','--noproxy','*','-sS','-i','--http1.1','-H','Host: 192.168.10.1','-H','Connection: close','--connect-timeout','4','--max-time','12']
        if proto=='https': cmd.append('-k')
        cmd.append(f'{proto}://127.0.0.1:{port}{path}')
        item=folder/(proto+'-'+Path(path).name)
        r=subprocess.run(cmd,capture_output=True)
        Path(str(item)+'.http').write_bytes(r.stdout)
        Path(str(item)+'.err').write_bytes(r.stderr)
        head,_,body=r.stdout.partition(b'\r\n\r\n')
        d[path]={'command':shlex.join(cmd),'curl_exit':r.returncode,'http':head.partition(b'\r\n')[0].decode(errors='replace'),'body_bytes':len(body),'matches_rootfs':body==(www/path[1:]).read_bytes(),'sha256':hashlib.sha256(body).hexdigest()}
(run/'page-check.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
