"""Compare the HTTP entity bodies to the unmodified vendor files."""
import os, pathlib, hashlib
P=pathlib.Path
O=P(os.environ['O'])
W=P(os.environ['W'])
for response,filename in [('probes.txt','index.html'),('login-page.http','desktop/views/login/login.html'),('setup-page.http','desktop/views/setup/wizard.html'),('mid.http','index.html'),('repeat.http','index.html')]:
    src=W/'rootfs/html'/filename
    if not (O/response).exists():
        if response!="mid.http": print(response,'not collected')
        continue
    head,_,body=(O/response).read_bytes().partition(b'\r\n\r\n')
    print(response,head.split(b'\r\n',1)[0].decode('latin1'),len(body),hashlib.sha256(body).hexdigest(),'identical' if body==src.read_bytes() else 'different',filename)
