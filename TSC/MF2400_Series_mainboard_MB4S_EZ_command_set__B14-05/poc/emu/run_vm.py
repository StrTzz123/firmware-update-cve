"""One system-mode QEMU at a time. Keep the QMP transcript and bounded TCG diagnostics."""
import socket, os, sys, time, subprocess, json, shlex, threading, signal, datetime
from pathlib import Path
out=Path(os.environ.get('B14_OUT','out'))
if not out.resolve().is_relative_to(Path('out').resolve()):
    raise ValueError('output must be in out/')
image=Path('_work/unpacked/MB4S.bin')
assert image.read_bytes()[:4]==bytes.fromhex('18f09fe5')
name=sys.argv[1]
if name not in 'arm926 flat uart adc nand clock pit ticks pitirq ohci mdio emac extended phy queue lan'.split():
    raise ValueError('unknown stage')
cpu='arm926'
machine='none'
ram='576M'
extra=[]
if name!='arm926':
    ram='4G'
    machine='none,memory-backend=ram'
    extra=['-object','memory-backend-ram,id=ram,size=4G,reserve=off']

def init32(addr,value):
    extra.extend(['-device',f'loader,addr={addr:#x},data={value:#x},data-len=4'])
if name not in ('arm926','flat'):
    init32(0xfffff214,0x202)
if name not in ('arm926','flat','uart'):
    init32(0xf804c030,0xfff)
if name not in ('arm926','flat','uart','adc'):
    init32(0x40000000,0xda)
if name not in ('arm926','flat','uart','adc','nand'):
    init32(0xfffffc68,0x40)
timer=name not in ('arm926','flat','uart','adc','nand','clock','mdio')
if timer:
    extra += ['-qtest','unix:_work/'+name+'.sock,server=on,wait=off','-qtest-log',str(out/name/'qtest.log')]
if timer and name!='pit':
    extra += ['-chardev','socket,path=_work/'+name+'.irq,id=timer,server=on,wait=off','-gdb','chardev:timer']
bridge=name in ('lan',)
if bridge:
    from ethernet import local_port
    port=local_port()
    port2=local_port(); port3=local_port()
    os.environ['B14_PORTS']='9100=%d,515=%d'%(port2,port3)
    (out/name).mkdir(parents=True,exist_ok=True)
    (out/name/'extra_ports.txt').write_text('9100=%d 515=%d\n'%(port2,port3))
    extra.extend(['-netdev','stream,id=wire,server=on,addr.type=unix,addr.path=_work/'+name+'.net',
                  '-netdev',f'user,id=local,restrict=on,ipv6=off,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80,hostfwd=tcp:127.0.0.1:{port2}-10.0.2.15:9100,hostfwd=tcp:127.0.0.1:{port3}-10.0.2.15:515',
                  '-netdev','hubport,id=p0,hubid=0,netdev=wire','-netdev','hubport,id=p1,hubid=0,netdev=local',
                  '-object','filter-dump,id=capture,netdev=wire,file='+str(out/name/'wire.pcap')])
folder=out/name
folder.mkdir(exist_ok=True)
if (folder/'status.txt').exists():
    raise FileExistsError('Use commands.sh to preserve earlier results')
console=folder/'console.log'
console.write_bytes(b'')
cmd=['qemu-system-arm','-M',machine,'-cpu',cpu,'-m',ram,'-accel','tcg,thread=single','-smp','1','-nodefaults','-nic','none','-display','none','-no-reboot','-monitor','none','-serial','file:'+str(console),'-qmp','stdio','-S','-device','loader,file='+str(image)+',addr=0x20000000,cpu-num=0,force-raw=on','-d','in_asm,int,guest_errors,unimp']+extra
if bridge:
    del cmd[cmd.index('-nic'):cmd.index('-nic')+2]
    (folder/'host_port.txt').write_text(str(port)+'\n')
print(shlex.join(cmd), flush=True)
(folder/'command.txt').write_text(shlex.join(cmd)+'\n')
def timeout(a,b):
    raise TimeoutError('QMP deadline or signal')
for sig in (signal.SIGALRM,signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
    signal.signal(sig,timeout)
def read_log(pipe):
    # The polling loop may produce many identical MMIO errors.
    size=0
    limit=96*1024*1024
    end=bytearray()
    with open(folder/'qemu.log','wb') as dst:
        while True:
            data=pipe.read1(32768)
            if not data: break
            if size < limit: dst.write(data[:limit-size])
            size+=len(data)
            end.extend(data)
            if len(end)>65536: del end[:-32768]
    (folder/'qemu.tail').write_bytes(end[-32768:])
    (folder/'qemu.bytes').write_text(f'stderr={size} head={min(limit,size)} tail={min(len(end),32768)}\n')
def rpc(command, **args):
    payload={'execute':command}
    if args: payload['arguments']=args
    wire=json.dumps(payload).encode()+b'\n'
    log.write(b'>> '+wire)
    p.stdin.write(wire)
    p.stdin.flush()
    while True:
        line=p.stdout.readline()
        if not line: raise RuntimeError('QMP EOF, see qemu.log')
        log.write(line)
        msg=json.loads(line)
        if 'error' in msg: raise RuntimeError(msg['error'])
        if 'return' in msg: return msg['return']
def hmp(s):
    return rpc('human-monitor-command',**{'command-line':s})
with open(folder/'monitor.jsonl','wb',buffering=0) as log,open(folder/'registers.txt','w') as regs:
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    print('pid',p.pid, datetime.datetime.now(datetime.timezone.utc).isoformat(), flush=True)
    reader=threading.Thread(target=read_log,args=(p.stderr,),daemon=True)
    reader.start()
    try:
        signal.alarm(50 if bridge or name in ('extended','phy','queue') else 20)
        hello=p.stdout.readline()
        if not hello: raise RuntimeError('No greeting, see qemu.log')
        log.write(hello)
        rpc('qmp_capabilities')
        (folder/'mtree.txt').write_text(hmp('info mtree'))
        (folder/'loader.txt').write_text(hmp('xp /16wx 0x20000000')+hmp('xp /8wx 0x204bf450'))
        if timer:
            q=socket.socket(socket.AF_UNIX)
            q.settimeout(2)
            q.connect('_work/'+name+'.sock')
            qtfile=q.makefile('rb')
            def qt(s):
                q.sendall(s.encode()+b'\n')
                reply=qtfile.readline().decode().strip()
                if not reply.startswith('OK'): raise RuntimeError(reply)
                return reply[2:].strip()
            qom=rpc('query-cpus-fast')[0]['qom-path']
            print(qom, [r['name'] for r in rpc('qom-list',path=qom) if 'gpio' in r['name']])
            print('QTest',qt('readl 0x20000000'))
        elapsed=0
        for delay in [0,0.02,0.1,0.2,0.4]:
            if delay:
                rpc('cont')
                time.sleep(delay)
                rpc('stop')
                elapsed+=delay
            snap=hmp('info registers')
            regs.write('---- requested run time +%.3f s ----\n%s\n' % (elapsed, snap))
            regs.flush()
            print(elapsed, ' '.join(s for s in snap.split() if s.startswith(('R15=', 'R13=', 'PSR='))),flush=True)
        if timer:
            def peek():
                return ''.join(hmp('xp /'+x) for x in ['16wx 0x0','32wx 0xfffff080','16wx 0xfffff100','4wx 0xfffffe30','4wx 0x21d00618','8wx 0xfffff200','8wx 0x21cef4c8'])
            print(peek())
            (folder/'peripherals.txt').write_text(peek())
            print(qt(f'set_irq_in {qom} unnamed-gpio-in 0 0'))
        if timer and name!='pit':
            from timer import run
            if bridge or name in ('extended','phy','queue'):
                ss=subprocess.run(['ss','-H','-lntup'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                (folder/'ss.txt').write_bytes(b''.join(line for line in ss.stdout.splitlines(keepends=True) if (f'pid={p.pid},').encode() in line))
                (folder/'ss.status').write_text(f'ss -H -lntup, filtered on pid={p.pid}, returncode={ss.returncode}\n'+ss.stderr.decode())
                if bridge:
                    (folder/'usernet.txt').write_text(hmp('info usernet'))
                    run(folder,qt,qom,rpc,hmp,regs,count=int(os.environ.get('B14_TICKS','2100')),port=port)
                    ss2=subprocess.run(['ss','-H','-lntup'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
                    (folder/'ss_end.txt').write_bytes(b''.join(line for line in ss2.stdout.splitlines(keepends=True) if (f'pid={p.pid},').encode() in line))
                    (folder/'usernet_end.txt').write_text(hmp('info usernet'))
                else:
                    run(folder,qt,qom,rpc,hmp,regs,count=(2400 if name=='extended' else 600))
                (folder/'end.txt').write_text(peek()+hmp('xp /48wx 0xf802c000')+hmp('xp /32wx 0x23f07c00'))
            else:
                run(folder,qt,qom,rpc,hmp,regs)
        if name=='queue':
            tq=int(qt('readl 0xf802c01c'),16)
            if 0x20000000<=tq<0x24000000:
                ptr=int(qt(f'readl {tq:#x}'),16)
                if 0x20000000<=ptr<0x24000000:
                    (folder/'transmit.txt').write_text(hmp(f'xp /80bx {ptr:#x}'))
        (folder/'network.txt').write_text(hmp('info network'))
        rpc('quit')
    finally:
        signal.alarm(0)
        try: p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.terminate()
            try: p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        reader.join(5)
        print('exit',p.returncode,datetime.datetime.now(datetime.timezone.utc).isoformat(),flush=True)
        (folder/'status.txt').write_text('qemu pid=%d exit=%d console bytes=%d\n' % (p.pid,p.returncode,console.stat().st_size))
        if p.returncode: sys.exit(1)
