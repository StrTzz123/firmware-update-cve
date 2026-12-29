"""Collect a human-readable trial index, keeping byte-for-byte originals in each directory."""
import json, os, re, shutil
from pathlib import Path
O=Path(os.environ['OUT'])
log=O/'probes.txt'
net=O/'netstat.txt'
trials=['native','virt','dual','pon','boardread']
meta={}
def title(label):
    return ('\n----- '+label+' -----\n').encode()
def curltext(d,prefix):
    return ((d/(prefix+'.log')).read_bytes()+(d/(prefix+'.raw')).read_bytes()+
            ('\n[curl exit=%s stdout=%d bytes]\n'%((d/(prefix+'.exit')).read_text().strip(), (d/(prefix+'.raw')).stat().st_size)).encode())
with log.open('wb') as lp, net.open('wb') as ln:
    if (O/'boot.json').exists():
        meta['harness']=json.loads((O/'boot.json').read_text())
    lp.write(title('emu_boot_probe.py')+(O/'boot.log').read_bytes())
    if (O/'boot.curl.exit').exists():
        lp.write(title('harness curl')+curltext(O,'boot.curl'))
    if (O/'boot.console.log').exists():
        data=(O/'boot.console.log').read_bytes()
        ln.write(title('harness guest'))
        for m in re.finditer(rb'Active Internet connections .*?(?=# echo __RC_|\r?\n# )',data,re.S):
            ln.write(m.group().rstrip(b'\r\n')+b'\r\n')
    for label in trials:
        d=O/label
        info=json.loads((d/'run.json').read_text())
        if (d/'early.curl.exit').exists():
            info['supplementary_curl']={'time':(d/'early.time').read_text().strip(),'rc':int((d/'early.curl.exit').read_text()),'response_bytes':(d/'early.curl.raw').stat().st_size}
        meta[label]=info
        lp.write(title(label+' host 127.0.0.1:'+str(info['port'])+' -> guest '+info['guest']))
        if (d/'early.curl.exit').exists():
            lp.write(curltext(d,'early.curl'))
        lp.write((d/'probes.txt').read_bytes())
        ln.write(title(label+' guest'))
        if (d/'netstat.txt').stat().st_size:
            ln.write((d/'netstat.txt').read_bytes())
        elif b'=== NETSTAT ' in (d/'console.log').read_bytes():
            data=(d/'console.log').read_bytes()
            ln.write(b'[incomplete capture]\n'+data[data.index(b'=== NETSTAT '):])
    meta['stock']=(O/'stock/qemu.txt').read_text()
(O/'runs.json').write_text(json.dumps(meta,indent=2)+'\n')
shutil.copyfile(O/'pon/console.log',O/'console.log')
shutil.copyfile(O/'pon/ss.txt',O/'ss.txt')
