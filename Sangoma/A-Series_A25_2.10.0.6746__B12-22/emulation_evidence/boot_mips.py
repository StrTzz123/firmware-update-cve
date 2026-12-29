"""One local, network-isolated MIPS VM. QMP stdio, bounded trace, dump registers and stop."""
from pathlib import Path
import os,sys,subprocess as sp,shlex,json,signal,time,threading,datetime,contextlib,argparse
ap=argparse.ArgumentParser()
ap.add_argument('tag')
ap.add_argument('cpu')
ap.add_argument('--board',default='malta')
ap.add_argument('--mem',default='32M')
ap.add_argument('--secs',type=float,default=3)
ap.add_argument('--trace',default='in_asm,int,unimp,guest_errors,invalid_mem')
ap.add_argument('--extra',action='append',default=[])
ap.add_argument('--late',action='store_true')
ap.add_argument('--image',default='image.bin')
ap.add_argument('--observe',action='store_true')
ap.add_argument('--http',action='store_true')
args=ap.parse_args()
W=Path(os.environ["W"])
O=Path(os.environ["O"])
out=O/args.tag
out.mkdir(exist_ok=True)
assert out.resolve().parent==O
argv=['qemu-system-mips','-M',args.board,'-cpu',args.cpu,'-m',args.mem,'-accel','tcg,thread=single',
      '-nodefaults','-display','none','-monitor','none','-nic','none','-no-reboot','-S','-qmp','stdio',
      '-serial','file:'+str(out/'console.log'),'-serial','file:'+str(out/'serial1.log'),'-serial','file:'+str(out/'serial2.log'),'-d',args.trace,
      '-device','loader,file='+str(W/args.image)+',addr=0x4000,force-raw=on',
      '-device','loader,addr=0x80004000,cpu-num=0']
if args.http:
    argv[argv.index('-nic')+1]='user,model=pcnet,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:0-10.0.2.15:80'
for extra in args.extra: argv.extend(shlex.split(extra))
(out/'command.txt').write_text(shlex.join(argv)+'\n')
def timestamp(): return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")
def stop(sig,frame): raise TimeoutError(f"interrupt {sig}")
for sig in (signal.SIGALRM,signal.SIGHUP,signal.SIGTERM):signal.signal(sig,stop)
def drain():
    cap=8*1024*1024 if args.late else 2*1024*1024
    size=0
    with (out/'qemu.log').open('wb') as log:
        while True:
            chunk=proc.stderr.read1(65536)
            if not chunk: break
            if size < cap: log.write(chunk[:cap-size])
            size+=len(chunk)
    (out/'trace_bytes.txt').write_text(f'bytes received={size}, prefix saved={min(size,cap)}\n')
def readq():
    line=proc.stdout.readline()
    if not line:raise EOFError('QMP ended')
    qlog.write(timestamp()+' < '+line.decode())
    return json.loads(line)
def cmd(key,**kwargs):
    req={'execute':key}
    if kwargs: req['arguments']=kwargs
    packet=json.dumps(req)+'\n'
    qlog.write(timestamp()+' > '+packet)
    proc.stdin.write(packet.encode());proc.stdin.flush()
    while True:
        r=readq()
        if 'event' not in r: return r
def monitor(s):
    r=cmd('human-monitor-command',**{'command-line':s})
    regs.write(timestamp()+' '+s+'\n'+r.get('return',str(r)).replace('\r','')+'\n')
    return r.get('return','')
def probe():
    import re
    net=monitor('info usernet')
    (out/'usernet.txt').write_bytes(net.encode())
    m=re.search(r'TCP.*?127\.0\.0\.1\s+(\d+)\s+10\.0\.2\.15\s+80\b',net)
    if not m:
        vm.write('No matching usernet mapping. No HTTP attempted.\n')
        return
    port=int(m.group(1))
    ss=sp.run(['ss','-H','-lntp','sport = :'+str(port)],capture_output=True,timeout=4)
    (out/'ss-http.txt').write_bytes(ss.stdout)
    (out/'ss-http.stderr').write_bytes(ss.stderr)
    if not (b'pid='+str(proc.pid).encode()+b',') in ss.stdout:
        vm.write('No matching QEMU PID on endpoint. No HTTP attempted.\n')
        return
    argv=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','6','-i','-v','-sS',
          '-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
    (out/'curl-command.txt').write_text(shlex.join(argv)+'\n')
    with (out/'probes.txt').open('wb') as verbose,(out/'response.raw').open('wb') as response:
        call=sp.run(argv,stdout=response,stderr=verbose,timeout=9)
    (out/'curl.rc').write_text(str(call.returncode)+'\n')
    vm.write(f'{timestamp()} curl GET / local port={port} rc={call.returncode}\n')
with (out/'qmp.log').open('w') as qlog,(out/'registers.txt').open('w') as regs,(out/'vm.txt').open('w') as vm:
    proc=sp.Popen(argv,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,cwd=W)
    try:
        vm.write(f'{timestamp()} pid={proc.pid} started\n');vm.flush()
        t=threading.Thread(target=drain,daemon=True);t.start()
        signal.alarm(int(args.secs)+30)
        readq()
        cmd('qmp_capabilities')
        monitor('info registers')
        monitor('xp /8wx 0x4000')
        monitor('xp /4wx 0x1ffc000')
        monitor('info mtree -f')
        monitor('xp /8wx 0x1fc00200')
        cmd('query-status')
        start=time.monotonic()
        cmd('cont')
        for ix,dt in enumerate((0.05,0.5,1.2,30 if args.http else 2,args.secs) if args.late else (0.025,0.3,args.secs)):
            time.sleep(max(0,start+dt-time.monotonic()))
            cmd('stop')
            monitor('info registers')
            if args.observe and ix in (1,3,4):
                monitor("xp /4wx 0x8cb61c")
                monitor("xp /4wx 0x99381c")
                info=cmd('pmemsave',val=0x85b2f0,size=0x1000000-0x85b2f0,filename=str(W/(args.tag+str(ix)+'.ram')))
                if 'error' in info: vm.write(str(info)+'\n')
            if ix==(3 if args.late else 0):
                if not args.observe:monitor('log none')
                if args.late:
                    monitor('info pci')
                    monitor('info mtree')
                    monitor('xp /2wx 0x14000cf8')
                    monitor('xp /40wx 0x14000000')
                    monitor('xp /28wx 0x140000a0')
                    monitor('info mtree -f')
                    monitor('xp /8wx 0x1afe0000')
                    monitor('xp /4wx 0x1afe0c00')
                    monitor('xp /4wx 0x1fe0c00')
                monitor('xp /4wx 0x1ffc000')
            cmd('query-status')
            if ix==1:
                result=sp.run(['ss','-H','-lntup'],capture_output=True,timeout=4)
                lines=result.stdout.splitlines(keepends=True)
                data=b''.join(ln for ln in lines if f'pid={proc.pid},'.encode() in ln)
                (out/'netstat.txt').write_bytes(data)
                (out/'ss.stderr').write_bytes(result.stderr)
                vm.write(f'{timestamp()} ss -H -lntup, rc={result.returncode}, pid={proc.pid}, matching_bytes={len(data)}\n')
            if ix<(4 if args.late else 2):cmd('cont')
        if args.http:
            cmd('cont')
            probe()
            cmd('stop')
            monitor('info registers')
            cmd('pmemsave',val=0x85b2f0,size=0x1000000-0x85b2f0,filename=str(W/(args.tag+'5.ram')))
        cmd('quit')
    except EOFError as e:
        vm.write(f'{timestamp()} {e}\n')
    finally:
        signal.alarm(0)
        try:proc.wait(timeout=2)
        except sp.TimeoutExpired:
            proc.terminate()
            try:proc.wait(timeout=3)
            except sp.TimeoutExpired:proc.kill();proc.wait()
        t.join(timeout=2)
        vm.write(f'{timestamp()} pid={proc.pid} reaped rc={proc.returncode}\n')
print(args.tag,(out/'vm.txt').read_text(),(out/'trace_bytes.txt').read_text())
sys.exit(proc.returncode)
