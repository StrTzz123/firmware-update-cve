"""Launch one throwaway QEMU VM, record serial/guest snapshots and local HTTP, then reap it."""
import datetime, os, json, shlex, signal, socket, subprocess, time, re, sys
from pathlib import Path
base=Path.cwd()
work=base/'_work'
out=base/'out'/sys.argv[1]
out.mkdir(exist_ok=True)
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def now():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def note(*args):print(now(),*args,flush=True)
def stop(*args):raise KeyboardInterrupt
signal.signal(signal.SIGHUP,stop)
signal.signal(signal.SIGTERM,stop)
sockets=[socket.socket() for _ in range(2)]
for s in sockets:s.bind(('127.0.0.1',0))
ports={p:s.getsockname()[1] for p,s in zip([80,443],sockets)}
(out/'ports.json').write_text(json.dumps(ports,indent=2)+'\n')
forward=','.join(f'hostfwd=tcp:127.0.0.1:{v}-10.0.2.15:{p}' for p,v in ports.items())
cmd=['qemu-system-arm','-name','B07-16-virt','-accel','tcg','-M','virt,highmem=off','-cpu','cortex-a15','-m','768','-smp','2','-display','none','-monitor','none','-no-reboot','-kernel',str(kernel),'-initrd',str(work/'boot.cpio.gz'),'-append','console=ttyAMA0,115200 rdinit=/lab/entry.sh rootfstype=ramfs loglevel=7 panic=-1','-serial','file:'+str(out/'console.log'),'-pidfile',str(work/'virt.pid'),'-netdev','user,id=net0,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,'+forward,'-device','virtio-net-device,netdev=net0','-device','virtio-serial-device,id=vser','-chardev','file,id=diag,path='+str(out/'guest.log'),'-device','virtserialport,chardev=diag,name=lab.diag']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def capture_ss(fname):
    r=subprocess.run(['/usr/bin/ss','-lntp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],capture_output=True)
    (out/fname).write_bytes(r.stdout+r.stderr)
def probe(seq,port,path):
    protocol='http' if port==80 else 'https'
    label=protocol+('-index' if path=='/' else '-luci')
    tag=f'{seq:02}-{label}'
    curl=['/usr/bin/curl','-q','--noproxy','*','--http1.1','-sS','-i','--raw','--connect-timeout','3','--max-time','12','-H','Host: 192.168.0.1','-H','Connection: close']
    if port==443:curl+=['-k']
    curl += [f'{protocol}://127.0.0.1:{ports[port]}{path}']
    r=subprocess.run(curl,capture_output=True,timeout=18)
    (out/(tag+'.http')).write_bytes(r.stdout)
    (out/(tag+'.stderr')).write_bytes(r.stderr)
    with (out/'probes.txt').open('ab') as fp:
        fp.write(('\n### '+tag+'  '+now()+'\n$ '+shlex.join(curl)+'\n').encode())
        fp.write(r.stdout)
        fp.write(b'\n'+r.stderr+f'\n[curl exit={r.returncode}, received={len(r.stdout)} bytes]\n'.encode())
    note(tag,r.returncode,len(r.stdout),r.stdout.split(b'\r\n')[0][:75],r.stderr[:120])
    return r.returncode==0 and r.stdout.startswith(b'HTTP/')
def extract():
    for logfile in ['guest.log','console.log']:
        if not (out/logfile).exists():continue
        buf=(out/logfile).read_bytes()
        chunks=re.findall(b'=== NETSTAT ===\\r?\\n(.*?)=== END NETSTAT ===',buf,re.S)
        if chunks:
            (out/'netstat.txt').write_bytes(chunks[-1])
            return len(chunks)
    return 0
for s in sockets:s.close()
with (out/'qemu.log').open('wb') as err:
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=err,stderr=err)
    start=time.monotonic()
    note('PID',proc.pid,'local forwards',ports)
    try:
        time.sleep(2)
        capture_ss('host-ss.txt')
        deadlines=[28,55,88] if sys.argv[1]=='full' else [65,110,155,195,240,285]
        stock=sys.argv[1]=='stock-init'
        if stock:deadlines=[150,210,250,285,325,370,420,480,550]
        done_at=None
        for seq,deadline in enumerate(deadlines,1):
            while proc.poll() is None and time.monotonic()-start<deadline:
                time.sleep(1)
                if stock and b'END RC SEQUENCE' in (out/'guest.log').read_bytes():
                    if done_at is None:
                        done_at=time.monotonic()
                        note('end marker seen at t=',round(done_at-start))
                        break
                    if time.monotonic()-done_at>18:break
            if proc.poll() is not None:break
            note('VM uptime (host clock)',round(time.monotonic()-start),'snapshots',extract())
            http=probe(seq,80,'/')
            tls=probe(seq,443,'/')
            if tls:probe(seq,443,'/cgi-bin/luci')
            if http and not tls:probe(seq,80,'/cgi-bin/luci')
            if stock:
                if http and tls and done_at and time.monotonic()-done_at>18:break
                continue
            if http and tls and seq>=4 and sys.argv[1]!='full':
                g=(out/'guest.log').read_bytes()
                if b'END RC SEQUENCE' in g or seq>=5:break
        if proc.poll() is None:time.sleep(4)
    finally:
        if proc.poll() is None:
            note('stop own QEMU',proc.pid)
            proc.terminate()
            try:proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        note('QEMU exit',proc.returncode,'snapshots',extract())
        capture_ss('host-ss-after.txt')
        (out/'vm.exit').write_text(str(proc.returncode)+'\n')
