#!/usr/bin/env python3
import os,signal,shlex,socket,subprocess as sp,sys,time,datetime
from pathlib import Path
out=Path(os.environ['OUT'])
w=Path(os.environ['W'])
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
log=out/sys.argv[1]
log.mkdir(exist_ok=True)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def note(s):
    with (log/'run.txt').open('a') as f:print(now(),s,file=f)
    print(s,flush=True)
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sig,stop)
def owned():
    return [s for s in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if str(w)+'/' in s]
assert not owned(), 'active task VM'
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
first=sys.argv[1]=='malta-01'
rdinit='/lab/lab-init' if first else ('/init' if sys.argv[1]=='malta-02' else '/lab/agent')
cmd=['qemu-system-mips','-M','malta','-cpu','24Kf','-m','384','-accel','tcg','-display','none','-monitor','none','-serial','stdio','-kernel',str(kernel),'-initrd',str(w/'malta.cpio.gz'),'-append',f'console=ttyS0,115200 rdinit={rdinit} rootfstype=ramfs loglevel=7','-nic',f'user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80','-no-reboot','-pidfile',str(w/'malta.pid')]
serial=log/'console.log'
def content():
    return serial.read_bytes()
def wait_for(marker,limit):
    end=time.monotonic()+limit
    while proc.poll() is None and time.monotonic()<end:
        if marker in content():return True
        time.sleep(.25)
    note('marker timeout or VM exited: '+repr(marker))
    return False
def tx(line):
    note('serial > '+line)
    proc.stdin.write((line+'\n').encode());proc.stdin.flush()
extended=sys.argv[1]=='malta-05'
def probe(label,path='/'):
    ss=['ss','-lntp','sport','=',f':{port}']
    curl=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','6','--raw','-sS','-i','-v','-H','Connection: close',f'http://127.0.0.1:{port}{path}']
    with (log/(label+'.ss')).open('wb') as sf:sp.run(ss,stdout=sf,stderr=sp.STDOUT)
    note(shlex.join(curl))
    with (log/(label+'.http')).open('wb') as hf,(log/(label+'.curl')).open('wb') as ef:
        cp=sp.run(curl,stdout=hf,stderr=ef)
    note(f'{label}: curl exit={cp.returncode}')
note(shlex.join(cmd))
with serial.open('wb') as so,(log/'qemu.stderr').open('wb') as se:
    proc=sp.Popen(cmd,cwd=w,stdin=sp.PIPE,stdout=so,stderr=se)
    try:
        note(f'pid={proc.pid}, 127.0.0.1:{port} -> 10.0.2.15:80')
        wait_for(b'=== END settled ===',110 if extended else 32)
        if proc.poll() is None:
            probe('startup')
            if not first and b'=== END settled ===' in content():
                wait_for(b'=== END manual ===',18)
                probe('manual')
                if extended:
                    if (log/'manual.http').read_bytes().startswith(b'HTTP/1.1 200'):
                        probe('login','/login.html')
                    wait_for(b'=== END final ===',30)
                    probe('repeat')
            elif b'=== END settled ===' in content() and b':0050 ' not in content().split(b'=== NET settled ===')[-1]:
                tx('/bin/boa -c /etc -d &')
                time.sleep(5)
                tx('/lab/state manual')
                wait_for(b'=== END manual ===',6)
                probe('manual')
            time.sleep(1)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except sp.TimeoutExpired:
                proc.kill();proc.wait()
        note(f'QEMU exit={proc.returncode} task processes after wait={owned()}')
