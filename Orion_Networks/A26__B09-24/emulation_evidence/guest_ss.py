#!/usr/bin/env python3
"""Replay guest proc socket tables with iproute2 ss, isolated from live host sockets."""
from pathlib import Path
import sys, os, subprocess, re
out=Path('out')
for prefix in sys.argv[1:] or ['', 'check-']:
    data=(out/(prefix+'console.log')).read_bytes().replace(b'\r',b'').decode('utf-8','replace')
    with (out/(prefix+'netstat.txt')).open('w') as f:
        for point in ['early','late']:
            snapshot=data.split('=== BEGIN '+point+' ===\n',1)[1].split('=== END '+point+' ===',1)[0]
            print('===',point,'guest /proc/uptime',snapshot.splitlines()[0],'===',file=f)
            print(snapshot.split('=== SOCKETS ===\n',1)[1],file=f)
            base=Path('_work',prefix+point,'net').resolve()
            base.mkdir(parents=True,exist_ok=True)
            for name in ['tcp','tcp6','udp','udp6']:
                table=snapshot.split('=== TABLE '+name+' ===\n',1)[1].split('=== TABLE END '+name+' ===',1)[0]
                assert 'local_address' in table.splitlines()[0], table
                # Proc prints IPv4/6 as native 32-bit words. Guest MIPS is big endian.
                def reorder(m):
                    addr=m.group(1)
                    return ''.join(int(addr[i:i+8],16).to_bytes(4,sys.byteorder).hex().upper() for i in range(0,len(addr),8))
                lines=table.splitlines(keepends=True)
                for index in range(1,len(lines)):
                    assert re.match(r'\s*\d+:\s+[0-9A-F]+:',lines[index]), lines[index]
                    lines[index]=re.sub(r'(?<=\s)([0-9A-F]{8}|[0-9A-F]{32})(?=:[0-9A-F]{4}\s)',reorder,lines[index],count=2)
                (base/name).write_text(''.join(lines))
            print('=== Offline ss -lnut with PROC_ROOT set to guest snapshot ===',file=f,flush=True)
            env={'PATH':os.environ['PATH'],'LC_ALL':'C','PROC_ROOT':str(base.parent)}
            subprocess.run(['ss','-lnut'],env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
