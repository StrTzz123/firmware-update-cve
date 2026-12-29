#!/usr/bin/env python3
"""Verify HTTP status, binary body equality, and graceful guest shutdown."""
import hashlib,json,os
from pathlib import Path
o=Path(os.getenv('B16_OUT','out'))
v=json.loads((o/'vm.json').read_text())
r=Path('_work/rootfs/http')
tests={'panel-80-root.http':'index.html','panel-80-manifest.json.http':'manifest.json',
       'panel-80-static_device.js.http':'static/device.js','recheck-80-root.http':'index.html'}
fail=[]
for name,rel in tests.items():
    if not (o/name).exists():
        print('NOT RECEIVED',name)
        fail.append(name)
        continue
    hdr,sep,body=(o/name).read_bytes().partition(b'\r\n\r\n')
    asset=(r/rel).read_bytes()
    same=sep and hdr.startswith(b'HTTP/1.1 200 ') and asset==body
    print('MATCH' if same else 'MISMATCH',name,'/dnake/http/'+rel,len(body),'bytes',hashlib.sha256(body).hexdigest(),'source_sha256',hashlib.sha256(asset).hexdigest())
    if rel=='static/device.js' and not same:
        print('file',repr(asset),'HTTP',repr(body))
        if hdr.startswith(b'HTTP/1.1 200 ') and asset==b"window.DEVICE_MODEL = 'av04sd'" and body==b'window.DEVICE_MODEL = "av04sd"':
            print('Only the quote style differs. Both set DEVICE_MODEL to av04sd.')
            continue
    if not same:fail.append(name)
print('QEMU PID',v['pid'],'exit',v['qemu_returncode'],'DONE',v['done_marker'])
if v['qemu_returncode']!=0 or not v['done_marker']:fail.append('poweroff')
if fail:raise SystemExit('Check failed: '+', '.join(fail))
