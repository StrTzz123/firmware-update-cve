from pathlib import Path
import sys,subprocess as sp,hashlib
for run in sys.argv[1:]:
    d=Path('out',run)
    for name in ['root','home','root-repeat']:
        headers,body=(d/(name+'.http')).read_bytes().split(b'\r\n\r\n',1)
        native = 'www/home.html' if name=='home' else 'www/index.html'
        data=sp.check_output(['unsquashfs','-processors','2','-o','1441792','-cat','sample.fw',native])
        assert body==data
        print(run,name+'.http',len(body),'bytes',hashlib.sha256(body).hexdigest(),native,'byte-for-byte OK')
