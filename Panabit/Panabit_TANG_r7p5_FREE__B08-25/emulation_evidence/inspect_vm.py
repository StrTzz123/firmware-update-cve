#!/usr/bin/env python3
import sys,socket,json,re,subprocess,shlex,time
from pathlib import Path
d=Path('out')/sys.argv[1]
pid=int(Path('_work/qemu.pid').read_text().strip())
assert b'B08-25-compat' in Path(f'/proc/{pid}/cmdline').read_bytes()
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
s.settimeout(8)
s.connect('_work/qmp.sock')
f=s.makefile('rb')
def receive():
    while True:
        obj=json.loads(f.readline())
        if 'event' not in obj:return obj
def call(name,**a):
    s.sendall((json.dumps({'execute':name,'arguments':a})+'\r\n').encode())
    r=receive()
    if 'return' not in r: raise RuntimeError(r)
    return r['return']
receive()
call('qmp_capabilities')
def monitor(command):
    return call('human-monitor-command',**{'command-line':command})
if sys.argv[2]=='reboot':
    # SysV ctrlaltdel handler triggers shutdown -r; -no-reboot exits QEMU.
    print(monitor('sendkey ctrl-alt-delete'))
    sys.exit()
if sys.argv[2]=='stop':
    call('system_powerdown')
    print('ACPI power button sent')
    sys.exit()
if sys.argv[2]=='vga':
    call('screendump',filename=str(Path('_work/screen.ppm').resolve()))
    sys.exit()
info=monitor('info usernet')
print(info)
(d/'usernet.txt').write_text(info)
(d/'devices.txt').write_text(monitor('info network')+'\n'+monitor('info block'))
ports={}
for row in info.splitlines():
    if 'HOST_FORWARD' in row and 'TCP' in row:
        m=re.search(r'127\.0\.0\.1\s+(\d+)\s+192\.168\.0\.200\s+(80|443)\b',row)
        if m:ports[m[2]]=int(m[1])
assert set(ports)=={'80','443'},ports
(d/'ports.json').write_text(json.dumps(ports,indent=2)+'\n')
ss=subprocess.run(['ss','-lntp'],capture_output=True,check=True).stdout
(d/'host-ss.txt').write_bytes(b'\n'.join([ss.splitlines()[0]]+[r for r in ss.splitlines() if f'pid={pid},'.encode() in r])+b'\n')
if sys.argv[2]!='probe':sys.exit()
with (d/'probes.txt').open('wb') as combined:
    for scheme,p in [('http','80'),('https','443')]:
        cmd=['curl','-q','--noproxy','*','--max-time','12','--connect-timeout','5','-sS','-v','-i','--raw','--http1.1',
             '--connect-to',f'192.168.0.200:{p}:127.0.0.1:{ports[p]}','-H','Connection: close']
        if scheme=='https':cmd+=['-k']
        cmd+=[f'{scheme}://192.168.0.200/']
        t=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
        r=subprocess.run(cmd,capture_output=True)
        (d/(scheme+'.raw')).write_bytes(r.stdout)
        (d/(scheme+'.verbose')).write_bytes(r.stderr)
        (d/(scheme+'.exit')).write_text(str(r.returncode)+'\n')
        combined.write(f'\n{t} {shlex.join(cmd)}\nexit={r.returncode}\n--- stderr ---\n'.encode()+r.stderr+b'\n--- stdout ---\n'+r.stdout+b'\n')
        print(scheme,r.returncode,len(r.stdout),r.stdout[:230],r.stderr[-130:])

