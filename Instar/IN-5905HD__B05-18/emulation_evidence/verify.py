from pathlib import Path
from datetime import datetime
import json
out=Path("out")
modes=['direct','vendor','compat','media','static','paths','sdk','sensor','autoconf']
checks=[]
data=[]
for mode in modes:
    d=out/mode
    r=json.loads((d/'results.json').read_text())
    c=(d/'console.log').read_bytes()
    assert r['exit']==0 and b'reboot: Power down' in c
    assert r['mode']==mode
    assert r['probes']
    assert b'Linux version 6.1.0-50-armmp' in c
    assert b'inet addr:192.168.0.158' in c
    if data: assert datetime.fromisoformat(data[-1]['end'])<=datetime.fromisoformat(r['start'])
    assert 'restrict=on' in r['command'] and 'hostfwd=tcp:127.0.0.1:' in r['command']
    for p in r['probes']:
        name=p['tag']+'-'+(p['path'][1:].split('.')[0] or 'root')
        assert (d/(name+'.http')).stat().st_size==p['bytes']
        assert (d/(name+'.stderr')).read_text()==p['error']
        assert '127.0.0.1:'+str(r['host_port']) in (d/(p['tag']+'.host-ss')).read_text()
        if mode!='static':
            assert p['bytes']==0 and p['rc'] in (28,56)
        else:
            assert p['status']=='HTTP/1.1 200 OK' and p['rc']==0
    data.append(r)
    print(mode,r['start'],r['end'],r['pid'],r['host_port'],[p['rc'] for p in r['probes']],'poweroff OK')
for n in ('console.log','probes.txt','netstat.txt'):
    assert (out/n).read_bytes()==(out/'compat'/n).read_bytes()
assert (out/'boot.log').read_bytes()==(out/'boot.json').read_bytes()
assert json.loads((out/'boot.json').read_text())['outcome']=='UnsupportedArch'
assert 'encript' in (out/'autoconf'/'console.log').read_text(errors='replace')
assert (out/'console.log').read_bytes().count(b'HI_Websvr_Init: init media failed!')==28
assert not b'LISTEN' in (out/'netstat.txt').read_bytes()
assert (out/'netstat.txt').read_bytes().count(b':5353 ')==2
assert (out/'netstat.txt').read_bytes().count(b':33179 ')==2
assert (out/'static/check.txt').read_text().count('matches_payload True')==3
print('Validated serial VM lifecycle, raw results, port forwards, static payload matches and main log copies.')
(out/'runs.json').write_text(json.dumps(data,indent=2)+'\n')
