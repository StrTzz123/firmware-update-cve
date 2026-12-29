"""Single VM supervisor for the MCU experiment. Optional private slirp network. QMP runs only on stdio."""
import time, json, subprocess as sp, os, sys, shlex, signal, threading, re
from pathlib import Path
mode=sys.argv[1]
out=Path(os.getenv('B0613_OUT','out'))/mode
out.mkdir(exist_ok=False)
def log(s):
    print(s,flush=True)
def save(name,s):
    (out/name).write_text(s)
cmd=['qemu-system-arm','-M','netduinoplus2','-cpu','cortex-m4','-accel','tcg','-nic','none','-display','none','-monitor','none','-qmp','stdio','-S','-no-reboot','-no-shutdown',
     '-kernel','_work/reset.bin','-device','loader,file=_work/bank1.bin,addr=0x08010000,force-raw=on']
if mode!='stock':
    cmd+=['-plugin','_work/board.so,mode='+mode]

import socket
fds=()
forwards={}
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
if mode in ('lan','long','rtc','final'):
    a,b=socket.socketpair()
    fds=(a.fileno(),b.fileno())
    os.environ['B0613_LINK']=str(a.fileno())
    ports=[80,25000]
    if mode=='final' and os.getenv("EXTRA_HTTP")=='1': ports.append(10080)
    for guest_port in ports:
        hp=port()
        while hp in forwards.values(): hp=port()
        forwards[guest_port]=hp
    save('forwards.json',json.dumps(forwards,indent=2)+'\n')
    opts='user,id=lan0,restrict=on,ipv6=off,net=192.168.0.0/24,dhcpstart=192.168.0.100'
    for g,h in forwards.items(): opts+=f',hostfwd=tcp:127.0.0.1:{h}-192.168.0.100:{g}'
    cmd+=['-netdev',opts,'-netdev','hubport,id=n0,hubid=0,netdev=lan0',
          '-netdev',f'socket,id=cable,fd={b.fileno()}','-netdev','hubport,id=n1,hubid=0,netdev=cable']
for n in range(8):
    cmd+=['-serial','file:'+str(out/('uart%d.log'%(n+1)))]
cmd+=['-d','cpu_reset,in_asm,int,guest_errors,unimp']
save('command.txt',shlex.join(cmd)+'\n')
save('start.txt',time.strftime('%FT%T%z')+'\n')
log(shlex.join(cmd))
p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,bufsize=0,pass_fds=fds)
if fds: a.close(); b.close()
save('pid.txt',str(p.pid)+'\n')
def interrupt(*a): raise KeyboardInterrupt
signal.signal(signal.SIGTERM, interrupt)
signal.signal(signal.SIGHUP, interrupt)
qmp=open(out/'qmp.jsonl','wb')
def trace():
    # Limit repeated MMIO diagnostics, retaining an exact byte prefix, then stop logging using QMP.
    with open(out/'trace.log','wb') as f:
        n=0
        while True:
            b=p.stderr.read(65536)
            if not b: break
            if n<4*1024*1024: f.write(b[:4*1024*1024-n])
            n+=len(b)
        save('trace-bytes.txt',str(n)+'\n')
thr=threading.Thread(target=trace,daemon=True)
thr.start()
def read():
    line=p.stdout.readline()
    if not line: raise EOFError("QEMU closed QMP; see trace.log")
    qmp.write(line); qmp.flush()
    return json.loads(line)
def send(op,**kw):
    p.stdin.write((json.dumps({'execute':op,'arguments':kw})+'\n').encode())
    while True:
        msg=read()
        if 'error' in msg: raise RuntimeError(msg['error'])
        if 'return' in msg: return msg['return']
def hmp(s):
    return send('human-monitor-command',**{'command-line':s})
def slots():
    # Only the 12-byte header of each of seven network slots, no data buffers.
    return ''.join(hmp('xp /12bx %#x'%(0x20000804+i*0x820)) for i in range(7))
try:
    read()
    send('qmp_capabilities')
    save('mtree.txt',hmp('info mtree'))
    save('network.txt',hmp('info network'))
    save('roms.txt',hmp('info roms'))
    save('initial.txt',hmp('info registers')+hmp('xp /8wx 0x08010000')+hmp('xp /4wx 0x08190c00'))
    send('cont')
    start=time.monotonic()
    time.sleep(0.10)
    if p.poll() is not None: sys.exit(1)
    hmp('log none')
    with open(out/'registers.txt','w') as f:
        for after in [0.1,0.4,1.2,2.5]:
            time.sleep(max(0,after-(time.monotonic()-start)))
            status=send('query-status')
            if status['running']: send('stop')
            regs=hmp('info registers')
            f.write('t=%.3fs %s\n'%(time.monotonic()-start,status)+regs+'\n')
            f.write(hmp('xp /2wx 0x2000421c')+hmp('xp /4wx 0xe000e010'))
            f.flush()
            log(regs[:340])
            if not status['running']: break
            if after==0.4:
                with open(out/'ss.txt','wb') as ss,open(out/'ss.err','wb') as e:
                    ps=sp.Popen(['ss','-H','-lntup'],stdout=sp.PIPE,stderr=e)
                    for line in ps.stdout:
                        if ('pid=%d,'%p.pid).encode() in line: ss.write(line)
                    save('ss-status.txt',str(ps.wait())+'\n')
            if after<2.5: send('cont')

    if mode in ('lan','long','rtc','final') and status['running']:
        if mode=='final': save('slots-early.txt',slots())
        send('cont')
        deadline=start+(130 if mode=='long' else 35 if mode in ('rtc','final') else 20)
        next_sample=start+5
        while time.monotonic()<deadline:
            if b'Listeners Started' in (out/'uart5.log').read_bytes(): break
            if time.monotonic()>=next_sample:
                with (out/'timeline.txt').open('a') as fp:
                    fp.write('t=%.2f bytes=%d\n'%(time.monotonic()-start,(out/'uart5.log').stat().st_size))
                    fp.write(hmp('info registers').split('s00=')[0]+hmp('xp /4wx 0xe000ed24')+hmp('xp /2wx 0x2000421c')+hmp('xp /2wx 0x40002800')+hmp('xp /4wx 0x200001ac'))
                next_sample+=5
            time.sleep(0.25)
        time.sleep(1.5 if mode in ('rtc','final') else 0.5)
        save('when.txt','probe t=%.3fs\n'%(time.monotonic()-start))
        save('usernet.txt',hmp('info usernet'))
        if mode=='final':
            save('slots-ready.txt',slots())
            save('status-ready.json',json.dumps(send('query-status')))
            save('clock-ready.txt',hmp('xp /2wx 0x40002800')+hmp('xp /4wx 0x200001ac'))
            ss=sp.run(['ss','-H','-lntup'],stdout=sp.PIPE,stderr=sp.PIPE,check=True)
            (out/'ss-ready.txt').write_bytes(b''.join(x for x in ss.stdout.splitlines(keepends=True) if ('pid=%d,'%p.pid).encode() in x))
        for g,h in forwards.items():
            name='http-'+str(g)
            args=['curl','-q','--noproxy','*','--http1.1','--raw','-sSi','-v','--connect-timeout','2','--max-time','6',
                  '-H','Host: 192.168.0.100'+('' if g==80 else ':'+str(g)),'-H','Connection: close',f'http://127.0.0.1:{h}/']
            save(name+'.cmd',shlex.join(args)+'\n')
            with open(out/(name+'.raw'),'wb') as response,open(out/(name+'.log'),'wb') as err:
                rc=sp.run(args,stdout=response,stderr=err).returncode
            save(name+'.exit',str(rc)+'\n')
        time.sleep(1)
        if mode=='final':
            while time.monotonic()-start < 65:
                time.sleep(5)
                with (out/'timeline.txt').open('a') as fp:
                    fp.write('t=%.2f bytes=%d\n'%(time.monotonic()-start,(out/'uart5.log').stat().st_size))
                    fp.write(hmp('info registers').split('s00=')[0]+hmp('xp /4wx 0xe000ed24')+hmp('xp /2wx 0x40002800'))
            save('slots-end.txt',slots())
        save('after-net.txt',hmp('info usernet'))
        if send('query-status')['running']: send('stop')
    save('final.txt',''.join('> '+s+'\n'+hmp(s) for s in ['info registers','xp /4wx 0xe000ed04','xp /6wx 0xe000ed24','xp /4wx 0xe000e010','xp /4wx 0x40023800','xp /4wx 0x20000010','xp /4wx 0x2002f740','xp /32wx 0x2000cd64','xp /4wx 0xe000e100','xp /8wx 0x2000cc34','xp /8wx 0x40029000','xp /2wx 0x40002800','xp /8wx 0x200001a8','info network','info status']))
    send('quit')
finally:
    try: p.wait(2)
    except sp.TimeoutExpired:
        p.terminate()
        try: p.wait(2)
        except sp.TimeoutExpired: p.kill(); p.wait()
    thr.join(3); qmp.close()
    save('exit.txt','pid %s, exit %s, reaped %s\n'%(p.pid,p.returncode,time.strftime('%FT%T%z')))
    log((out/'exit.txt').read_text())
sys.exit(p.returncode)

