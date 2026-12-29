"""Boot the firmware via an ARM virt kernel, capture serial and check local HTTP only."""
from pathlib import Path
import datetime,signal,socket,sys,subprocess as sp,json,time,shlex,hashlib,os,re
B=Path.cwd()
W=Path(os.environ['W'])
O=Path(os.environ.get('O',str(B/'out')))
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
O.mkdir(exist_ok=True)
log=(O/'qemu-run.txt').open('w',buffering=1)
def note(*a):
    print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'),*a,file=log)
def stop(signum,frame):
    raise SystemExit(128+signum)
for s in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(s,stop)
# Do not stop or interact with other users' machines.
processes=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
if processes.returncode not in (0,1) or str(B/'_work')+'/' in processes.stdout:
    raise RuntimeError('the task already has a VM or pgrep failed')
sockets={g:socket.socket() for g in [80,8070,8080]}
for s in sockets.values(): s.bind(('127.0.0.1',0))
ports={g:s.getsockname()[1] for g,s in sockets.items()}
addr='10.0.2.15'
forward=','.join(f'hostfwd=tcp:127.0.0.1:{p}-{addr}:{g}' for g,p in ports.items())
vm=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','512','-smp','1',
    '-display','none','-monitor','none','-serial','stdio','-no-reboot',
    '-kernel',str(K),'-initrd',str(W/'run.cpio'),'-append',
    'console=ttyAMA0,115200 rdinit=/init loglevel=7 mw_total_mem=512 mw_os_mem=352',
    '-netdev','user,id=n0,restrict=on,ipv6=off,'+forward,'-device','virtio-net-device,netdev=n0',
    '-device','virtio-rng-device','-pidfile',str(W/'vm.pid')]
serial=O/'console.log'
summary={'kernel':str(K),'guest':addr,'ports':ports,'http':[]}
def capture(guest,path,label,relative=None):
    url=f'http://127.0.0.1:{ports[guest]}{path}'
    raw=O/(label+'.http')
    err=O/(label+'.stderr')
    cmd=['curl','-q','--noproxy','*','--http1.1','-i','-sS','--max-time','4','--connect-timeout','2','-H','Connection: close',url]
    note(shlex.join(cmd))
    with raw.open('wb') as out,err.open('wb') as e:
        ret=sp.run(cmd,stdout=out,stderr=e,timeout=7)
    data=raw.read_bytes()
    first,_,body=data.partition(b'\r\n\r\n')
    result={'guest_port':guest,'path':path,'file':raw.name,'exit':ret.returncode,
            'status':first.split(b'\r\n')[0].decode('latin1'),'body_bytes':len(body)}
    if relative:
        src=W/'e/rootfs/usr/share/web-data'/relative
        result.update(firmware_path=str(src.relative_to(W/'e/rootfs')))
        result.update(sha256=hashlib.sha256(body).hexdigest(),matches_firmware=src.read_bytes()==body)
    summary['http'].append(result)
    with (O/'probes.txt').open('ab') as f:
        f.write(('$ '+shlex.join(cmd)+'\n').encode()+data+err.read_bytes()+f'\n[curl exit={ret.returncode}]\n\n'.encode())
    note(result)
    return result
(O/'probes.txt').write_bytes(b'')
note(shlex.join(vm))
for s in sockets.values(): s.close()
with serial.open('wb') as c,(O/'qemu-stderr.log').open('wb') as e:
    p=sp.Popen(vm,stdin=sp.DEVNULL,stdout=c,stderr=e,cwd=W)
    try:
        note('PID',p.pid)
        start=time.monotonic()
        sent=repeat=False
        while time.monotonic()-start < 170:
            data=serial.read_bytes()
            if p.poll() is not None:
                note('QEMU exited before collection completed')
                break
            if b'=== B04 probe now ===' in data and not sent:
                sent=True
                sockets_dump=sp.check_output(['ss','-ltnp'])
                (O/'host-ss.txt').write_bytes(b''.join(line for line in sockets_dump.splitlines(True)
                    if b'pid=%d,'%p.pid in line or line.startswith(b'State')))
                page=capture(80,'/','root80','index.html')
                if not page.get('matches_firmware'):
                    page=capture(80,'/index.html','index80','index.html')
                if page.get('matches_firmware'):
                    html=(W/'e/rootfs/usr/share/web-data/index.html').read_text()
                    for rel in re.findall(r'\./(static/(?:js|css)/(?:app|vendor|manifest)\.[a-f0-9]+\.(?:css|js))',html):
                        capture(80,'/'+rel,('style' if rel.endswith('.css') else Path(rel).name.split('.')[0])+'80',rel)
                capture(8080,'/','root8080')
                obj=capture(8080,'/download/index.html','index8080','index.html')
                if obj.get('matches_firmware'):
                    # Test link and script resources referenced by this firmware's own page.
                    html=(W/'e/rootfs/usr/share/web-data/index.html').read_text()
                    css=re.search(r'\./(static/css/app\.[0-9a-f]+\.css)',html)
                    if css: capture(8080,'/download/'+css[1],'style8080',css[1])
                    for rel in re.findall(r'\./(static/js/(?:app|vendor|manifest)\.[a-f0-9]+\.js)',html):
                        capture(8080,'/download/'+rel,Path(rel).name.split('.')[0]+'8080',rel)
                capture(8070,'/','root8070')
            if b'=== B04 repeat now ===' in data and not repeat:
                repeat=True
                capture(80,'/','root80-late','index.html')
            if b'=== B04 done ===' in data:
                note('observer finished')
                time.sleep(0.5)
                break
            if b'Kernel panic' in data:
                time.sleep(1)
                note('kernel panic')
                break
            time.sleep(.3)
        else: note('timed out at 170s')
    finally:
        if p.poll() is None:
            note('stopping owned QEMU',p.pid)
            p.terminate()
            try: p.wait(6)
            except sp.TimeoutExpired: p.kill(); p.wait()
        note('QEMU return code',p.returncode)
data=serial.read_bytes()
for name,first,last in [('netstat.txt','netstat','end netstat'),('netstat-late.txt','late netstat','end late netstat'),
                        ('dmesg.log','dmesg','end dmesg'),('state.txt','state','netstat'),('state-late.txt','late state','late netstat'),
                        ('netstat-early.txt','early netstat','end early netstat'),
                        ('sockets.txt','sockets','end sockets'),('sockets-late.txt','late sockets','end late sockets')]:
    a=('=== B04 '+first+' ===').encode()
    b=('=== B04 '+last+' ===').encode()
    if a in data and b in data.split(a,1)[1]:
        (O/name).write_bytes(data.split(a,1)[1].split(b,1)[0].lstrip(b'\r\n'))
summary.update(pid=p.pid,rc=p.returncode,rc5_complete=b'=== B04 rc5 scripts completed ===' in data,
               observations_complete=b'=== B04 done ===' in data,console_bytes=len(data))
(O/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
note('own process reaped',p.pid)
print(json.dumps(summary,indent=2))
