"""Run one MIPS system at a time. No network backends, monitor via private standard IO only."""
import os, sys, time, json, subprocess as sp, threading, shlex, signal, re, socket
from pathlib import Path
W=Path(os.environ['W'])
OUT=Path(os.environ['OUT'])
name=sys.argv[1]
dest=OUT/name
dest.mkdir(exist_ok=True)
nos=W/'images/NOS.bin'
rom=W/'images/rom.bin'
options={'uart':['-kernel',str(nos)],'io':['-kernel',str(nos)],'masked':['-kernel',str(nos)],'nos':['-kernel',str(nos)],'rom':['-bios',str(rom)]}
model=name.startswith('model')
if model:
    options[name]=options['rom' if 'rom' in name else 'nos']+['-plugin',str(W/'board.so')+',tx='+str(dest/'uart.log')+',io='+str(dest/'mmio.log')]
if name=='model1':   # Original prototype used QEMU short-form options (filenames ending in =on).
    options[name][-1]=options[name][-1].replace(',tx=',',').replace(',io=',',')
cmd=['qemu-system-mips','-name','B10-27-'+name,'-M','malta','-cpu','74Kf','-accel','tcg','-m','128M','-smp','1','-no-user-config','-display','none','-monitor','none','-serial','file:'+str(dest/'console.log'),'-serial','file:'+str(dest/'serial1.log'),'-serial','file:'+str(dest/'serial2.log'),'-no-reboot','-nic','none','-qmp','stdio','-S','-d','cpu_reset,in_asm']+options[name]
if model: cmd[cmd.index('cpu_reset,in_asm')]='in_asm,int'
if name=='uart':
    cmd+=['-chardev','file,id=bcm,path='+str(dest/'uart.log'),'-device','isa-serial,iobase=0x300,irq=5,index=3,chardev=bcm']
    cmd[cmd.index('cpu_reset,in_asm')]='in_asm,int'
if name=='io': cmd[cmd.index('cpu_reset,in_asm')]='int,guest_errors,trace:memory_region_ops_read,trace:memory_region_ops_write'
network='net' in name
if network:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    cmd[cmd.index('-nic')+1]=f'user,model=pcnet,restrict=on,ipv6=off,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80'
    if '11' in name:
        cmd[cmd.index('-nic')+1]=f'user,model=pcnet,restrict=on,ipv6=off,net=10.144.2.0/24,host=10.144.2.1,dhcpstart=10.144.2.126,hostfwd=tcp:127.0.0.1:{port}-10.144.2.126:80'
    if name=='modelirq11netcheck':
        i=cmd.index('-nic')
        cmd[i:i+2]=['-netdev',cmd[i+1].replace('model=pcnet','id=labnic'),'-device','pcnet,netdev=labnic','-object','filter-dump,id=guestcapture,netdev=labnic,file='+str(dest/'guest.pcap')]
    (dest/'host_port.txt').write_text(str(port)+'\n')
    if name=='modelirq7net':
        cmd[cmd.index('in_asm,int')]='in_asm,int,trace:empty_slot_write'
def probe():
    ss=sp.run(['ss','-H','-lntup'],capture_output=True,text=True,check=True)
    lines=[s for s in ss.stdout.splitlines(True) if f'pid={p.pid},' in s]
    (dest/'ss-live.txt').write_text(''.join(lines))
    if not any(f'127.0.0.1:{port} ' in s for s in lines):
        (dest/'curl.exit').write_text('no QEMU listener, skipped\n')
        return
    argv=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5','--http1.1','-sv','--raw','-i','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
    if '11' in name: argv[argv.index('Host: 192.168.0.1')]='Host: 10.144.2.126'
    (dest/'curl.argv').write_text(shlex.join(argv)+'\n')
    with open(dest/'probes.txt','wb') as f:
        res=sp.run(argv,stdout=f,stderr=sp.STDOUT,timeout=9)
    (dest/'curl.exit').write_text(str(res.returncode)+'\n')
(dest/'argv.txt').write_text(shlex.join(cmd)+'\n')
print('Starting',name,flush=True)
def interrupt(*_):
    raise InterruptedError
signal.signal(signal.SIGTERM,interrupt)
signal.signal(signal.SIGHUP,interrupt)
signal.signal(signal.SIGALRM,interrupt)
duration=36 if name=='modelirq11netcheck' else 75 if 'long' in name else 24 if network or 'wait' in name else 6
signal.alarm(duration+25)
def trace_reader():
    with open(dest/'trace.log','wb') as tr:
        budget=8*1024*1024
        total=0
        while True:
            chunk=p.stderr.read1(65536)
            if not chunk: break
            if total<budget:
                tr.write(chunk[:budget-total])
            total+=len(chunk)
        (dest/'trace.bytes').write_text(str(total)+'\n')
def response():
    while True:
        line=p.stdout.readline()
        if not line: raise EOFError
        log.write(line.decode())
        x=json.loads(line)
        if 'event' not in x: return x
def qmp(action,**kw):
    msg=json.dumps({'execute':action,'arguments':kw})+'\n'
    log.write('> '+msg)
    p.stdin.write(msg.encode());p.stdin.flush()
    r=response()
    if 'error' in r: raise RuntimeError(r)
    return r.get('return')
def hmp(action):
    return qmp('human-monitor-command',**{'command-line':action})
with open(dest/'qmp.log','w',buffering=1) as log, open(dest/'state.txt','w',buffering=1) as state:
    p=sp.Popen(cmd,cwd=W,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE)
    print('PID',p.pid,file=state)
    t=threading.Thread(target=trace_reader,daemon=True)
    t.start()
    try:
        response();qmp('qmp_capabilities')
        (dest/'mtree.txt').write_text(hmp('info mtree'))
        print('=== Reset ===',hmp('info registers'),file=state)
        if model or name in ('masked','io','uart'):
            for act in ('info pic','o /b 0x21 0xff','o /b 0xa1 0xff','i /b 0x21','i /b 0xa1','info pic'):
                print(act,hmp(act),file=state)
        if 'irq' in name:
            for act in ('o /b 0x20 0x11','o /b 0x21 0x20','o /b 0x21 4','o /b 0x21 3','o /b 0xa1 0xff','o /b 0x21 0xef','info pic'):
                print(act,hmp(act),file=state)
        start=time.monotonic()
        qmp('cont')
        for delay in [0.05,0.3,1,3,6]+([10,15,20,30,45,60,75] if duration==75 else [15,20,25,36] if duration==36 else [10,15,24] if duration==24 else []):
            time.sleep(max(0,start+delay-time.monotonic()))
            qmp('stop')
            print('=== %.3f s ==='%(time.monotonic()-start),hmp('info registers'),file=state)
            if delay==0.05:
                print('=== PIC ===',hmp('info pic'),file=state)
                (dest/'mtree-active.txt').write_text(hmp('info mtree'))
            if duration>6:
                print('UART bytes:',(dest/'uart.log').stat().st_size,file=state)
            if delay==(duration if duration>6 else (3 if model or name in ('masked','io','uart') else 0.05)):
                print('=== First network snapshot ===',repr(hmp('info network')),file=state)
                print('=== Initial trace setting ===',hmp('log none'),file=state)
            if model and delay in (1,6):
                for action in (['xp /1wx 0x35d7c80','xp /1wx 0x35e64a0','xp /1wx 0x361dd10'] if 'rom' in name else ['xp /1wx 0x141e428','xp /1wx 0x141e4bc','xp /1wx 0x1784228']):
                    print(action,hmp(action),file=state)
            if network and delay in ([6,25] if duration==36 else [60] if duration==75 else [15]):
                print('User network before GET',hmp('info usernet'),file=state)
                qmp('cont')
                probe()
                if duration==36:
                    print('After GET',hmp('info usernet'),file=state)
                    if delay==6:
                        for fn in ['ss-live.txt','curl.argv','probes.txt','curl.exit']:
                            if (dest/fn).exists(): (dest/fn).rename(dest/('early-'+fn))
                continue
            if delay==duration:
                if network: (dest/'usernet.txt').write_text(hmp('info usernet'))
                print('Final PIC',hmp('info pic'),file=state)
                with open(dest/'netstat.txt','w') as nf:
                    print('QEMU monitor: info network',file=nf,flush=True)
                    print(hmp('info network'),file=nf,flush=True)
                    print('ss -H -lntup (host, only this QEMU PID %d)'%p.pid,file=nf,flush=True)
                    result=sp.run(['ss','-H','-lntup'],capture_output=True,text=True)
                    nf.write(''.join(s for s in result.stdout.splitlines(True) if f'pid={p.pid},' in s))
                    nf.write(result.stderr)
                break
            qmp('cont')
        qmp('quit')
    except (EOFError,BrokenPipeError):
        print('Monitor closed',file=state)
    finally:
        signal.alarm(0)
        try: p.wait(timeout=2)
        except sp.TimeoutExpired:
            p.terminate()
            try: p.wait(timeout=2)
            except sp.TimeoutExpired: p.kill();p.wait()
        t.join(4)
        print('QEMU return code',p.returncode,file=state)
        print(name,'PID',p.pid,'exit',p.returncode)
