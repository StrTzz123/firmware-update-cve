"""Save per-request raw HTTP replies, curl stderr and local port evidence."""
import json,os,pathlib,subprocess,shlex,sys,datetime,re
from pathlib import Path
o=Path(os.environ['O'])
w=Path(os.environ['W'])
pid=int((w/'qemu.pid').read_text())
ports=json.loads((o/'ports.json').read_text())
ss=subprocess.check_output(['ss','-lntp']).splitlines(keepends=True)
match=[row for row in ss[1:] if f'pid={pid},'.encode() in row]
assert all(any(f'127.0.0.1:{p} '.encode() in row for row in match) for p in ports.values()),'Missing local QEMU forward'
(o/'host-ss.txt').write_bytes(ss[0]+b''.join(match))
results=[]
with (o/'probes.txt').open('wb') as full:
    for proto,port in [('http','80'),('https','443')]:
        name=f'{proto}-root'
        args=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--raw','--connect-timeout','4','--max-time','20','-H','Host: 192.168.0.1','-H','Connection: close']
        if proto=='https': args+=['-k']
        args+=[f'{proto}://127.0.0.1:{ports[port]}/']
        stamp=datetime.datetime.now().astimezone().isoformat(timespec='seconds')
        r=subprocess.run(args,capture_output=True)
        (o/(name+'.raw')).write_bytes(r.stdout)
        (o/(name+'.stderr')).write_bytes(r.stderr)
        full.write(f'== {stamp} ==\n$ {shlex.join(args)}\n'.encode()+r.stdout+b'\n'+r.stderr+f'\ncurl_exit={r.returncode}\n\n'.encode())
        first=r.stdout.partition(b'\r\n')[0][:140].decode('latin-1')
        item=dict(time=stamp,probe='GET /',scheme=proto,host_port=ports[port],guest_port=int(port),status=first,curl_exit=r.returncode,bytes=len(r.stdout))
        print(item,flush=True)
        results.append(item)
(o/'http-results.json').write_text(json.dumps(results,indent=2)+'\n')
