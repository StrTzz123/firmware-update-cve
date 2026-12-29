#!/usr/bin/env python3
from pathlib import Path
import json,os,subprocess,shutil
O=Path(os.environ['OUT'])
out=O.parent
data={}
with (out/'probes.txt').open('wb') as dst,(out/'netstat.txt').open('wb') as ss:
    dst.write(b'emu_boot_probe.py --probe "GET /"  (before manual QEMU)\n'+(out/'boot.log').read_bytes())
    ss.write(b'Host ss -H -lntup, filtered by live VM PID only. QEMU sockets, not a guest listener list.\n')
    for name in ('network','alternate','repeat'):
        d=O/name
        if not (d/'forward.txt').exists():continue
        serial=d/'tx.bin'
        shutil.copyfile(serial,out/('console.log' if name=='network' else f'console_{name}.log'))
        irq=subprocess.check_output(['python',str(O/'irq_end.py'),name])
        (d/'irq.txt').write_bytes(irq)
        pid=(d/'pid.txt').read_text().strip()
        fwd=(d/'forward.txt').read_text().strip()
        head=f'\n--- {name}   PID {pid}   {fwd} ---\n'.encode()
        ss.write(head+(d/'ss.txt').read_bytes()+(d/'ss.err').read_bytes())
        dst.write(head)
        probes=[]
        for path in sorted(d.glob('curl-*.cmd')):
            tag=path.stem
            code=int(path.with_suffix('.exit').read_text())
            raw=path.with_suffix('.out').read_bytes()
            err=path.with_suffix('.err').read_bytes()
            probes.append(dict(after_s=int(tag.split('-')[1]),curl_exit=code,stdout_bytes=len(raw)))
            dst.write(f'\n[{tag}] exit={code} stdout_bytes={len(raw)}\n'.encode()+path.read_bytes())
            dst.write(b'---- stderr ----\n'+err+b'\n---- stdout ----\n'+raw+b'\n')
        data[name]=dict(pid=int(pid),qemu_exit=int((d/'exit.txt').read_text()),forward=fwd,uart_bytes=serial.stat().st_size,
                        flash='sample.fw' if name!='alternate' else 'SC5238 profile alias in temporary flash',probes=probes)
(out/'manual.json').write_text(json.dumps(data,indent=2)+'\n')
print(json.dumps(data,indent=1))
