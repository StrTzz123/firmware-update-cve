from pathlib import Path
import hashlib
web = Path('_work/rootfs/mnt/mtd/ipc/web')
for tag,filename in [('root','index.html'), ('firstpage','firstpage.html'), ('update','update.html')]:
    raw=(Path('out/static')/('static-'+tag+'.http')).read_bytes()
    headers,body=raw.split(b'\r\n\r\n',1)
    orig=(web/filename).read_bytes()
    status=headers.splitlines()[0]
    print(filename,status.decode(),len(body),'bytes',hashlib.sha256(body).hexdigest(),'matches_payload',body==orig)
    if not status.startswith(b'HTTP/1.1 200') or body!=orig: raise SystemExit(1)
