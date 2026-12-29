from pathlib import Path
import os,json,re
d=Path(os.environ['O'])
if (d/'harness-console.log').is_file():
    log=(d/'harness-console.log').read_bytes()
    blocks=re.findall(rb'Active Internet connections \(only servers\).*?(?=(?:# )?echo __RC_|\Z)',log,re.S)
    valid=[b for b in blocks if b'LISTEN' in b and b'lighttpd' in b]
    if valid: (d/'harness-netstat.txt').write_bytes(valid[-1])
if (d/'boot.json').is_file():
    j=json.loads((d/'boot.json').read_text())
    for r in j.get('probes',[]):
        if r['probe']==dict(method='GET',path='/') and r.get('resp_bytes'):
            raw=r['resp_head'].encode('latin1')
            if len(raw)==r['resp_bytes']: (d/'harness-http.txt').write_bytes(raw)
