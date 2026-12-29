#!/usr/bin/env python3
from pathlib import Path
import sys,base64
d=Path(sys.argv[1])
s=(d/'guest-serial.log').read_bytes()
a,b=b'[lab] guest response base64 begin',b'[lab] guest response base64 end'
if a in s and b in s:
    parts=s.split(a,1)[-1].split(b,1)[0]
    resp=base64.b64decode(b''.join(parts.split()),validate=True)
    (d/'guest-https.raw').write_bytes(resp)
    print('guest HTTPS bytes',len(resp))
else:
    print('No complete guest response frame obtained')
a,b=b'[lab] page response base64 begin',b'[lab] page response base64 end'
if a in s and b in s:
    parts=s.split(a,1)[-1].split(b,1)[0]
    resp=base64.b64decode(b''.join(parts.split()),validate=True)
    (d/'guest-page.raw').write_bytes(resp)
    print('guest landing page bytes',len(resp))
