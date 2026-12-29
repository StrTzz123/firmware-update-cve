"""One isolated big-endian Malta guest. Record QMP, serial, QEMU trace and one local GET."""
import argparse, os, subprocess as sp, time, socket, json, signal, threading, shlex
from pathlib import Path
from datetime import datetime
ap=argparse.ArgumentParser()
ap.add_argument('name')
ap.add_argument('--early', action='store_true', help='also GET / at the first UART startup line')
ap.add_argument('--nor',action='store_true')
ap.add_argument('--spi',action='store_true')
ap.add_argument('--board', action='store_true')
ap.add_argument('--pic-io', action='store_true')
ap.add_argument('--mask-pic', action='store_true')
ap.add_argument('--cpu',default='24Kc')
ap.add_argument('--seconds',type=float,default=5)
args=ap.parse_args()
if args.early and not args.nor: ap.error('--early requires --nor')
if not args.name.isalnum(): ap.error("run name must be alphanumeric")
if (args.spi or args.nor) and not args.board: ap.error("use --board for SPI")
work=Path('_work')
dst=Path('out')/args.name
dst.mkdir()
(work/'blank.bin').write_bytes(bytes(4*1024*1024))
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
fifo=work/'trace.fifo'
fifo.unlink(missing_ok=True)
os.mkfifo(fifo)
keeper=os.open(fifo,os.O_RDWR)
with (dst/'trace.log').open('wb') as trace:
    def consume():
        count=0
        with fifo.open('rb',buffering=0) as f:
            while chunk:=f.read(65536):
                if count < 4194304: trace.write(chunk[:4194304-count])
                count+=len(chunk)
        (dst/'trace.bytes').write_text(str(count)+'\n')
    thread=threading.Thread(target=consume,daemon=True)
    thread.start()
    cmd=['qemu-system-mips','-M','malta','-cpu',args.cpu,'-m','256M','-accel','tcg','-display','none',
         '-monitor','none','-qmp','stdio','-serial','file:'+str(dst/'console.log'),
         '-serial','file:'+str(dst/'serial1.log'),'-serial','file:'+str(dst/'serial2.log'),
         '-bios',str(work/'blank.bin'),'-device','loader,file=_work/payload/firmware.bin,addr=0x10000,force-raw=on',
         '-device','loader,addr=0x80010000,cpu-num=0','-S','-no-reboot',
         '-nic',f'user,model=pcnet,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80',
         '-d','in_asm,int,guest_errors,unimp,invalid_mem','-D',str(fifo)]
    if args.board:
        cmd+=['-plugin','_work/board.so,dir='+str(dst)+(',spi=nor' if args.nor else ',spi=on' if args.spi else '')]
    if args.mask_pic:
        cmd+=['-device','loader,addr=0x10000021,data=0xff,data-len=1',
              '-device','loader,addr=0x100000a1,data=0xff,data-len=1']
    meta=(dst/'run.log').open('w',buffering=1)
    def note(*msg): print(datetime.now().astimezone().isoformat(),*msg,file=meta,flush=True)
    note(shlex.join(cmd))
    p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=(dst/'stderr.log').open('wb'),text=True)
    note('pid',p.pid,'port',port)
    def interrupted(*_): raise TimeoutError('VM watchdog')
    for sig in (signal.SIGALRM,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,interrupted)
    signal.alarm(int(args.seconds)+30)
    qfile=(dst/'qmp.jsonl').open('w',buffering=1)
    monitor=(dst/'monitor.txt').open('w',buffering=1)
    def get():
        line=p.stdout.readline()
        if not line:raise RuntimeError('QEMU closed QMP, see stderr.log')
        qfile.write(line)
        return json.loads(line)
    def qmp(op,**kw):
        req=json.dumps({'execute':op,'arguments':kw})+'\n'
        p.stdin.write(req)
        p.stdin.flush()
        while True:
            r=get()
            if 'error' in r:raise RuntimeError(r)
            if 'return' in r:return r['return']
    def hmp(line):
        ans=qmp('human-monitor-command',**{'command-line':line})
        print(datetime.now().astimezone().isoformat(),line,file=monitor)
        print(ans,file=monitor)
    def http(filename):
        curl=['curl','-q','--noproxy','*','--http1.1','--max-time','4','--connect-timeout','2','-iv','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
        note(shlex.join(curl),filename)
        with (dst/filename).open('wb') as f:
            result=sp.run(curl,stdout=f,stderr=sp.STDOUT,timeout=7)
        note('curl exit',result.returncode,filename)
        hmp('info usernet')
    try:
        get()
        qmp('qmp_capabilities')
        hmp('info mtree -f')
        hmp('info registers')
        hmp('xp /8wx 0x10000')
        hmp('info pic')
        if args.pic_io:
            hmp('o /b 0x21 0xff')
            hmp('o /b 0xa1 0xff')
            hmp('info pic')
        hmp('xp /1bx 0x10000021')
        if args.board:
            hmp('xp /1wx 0x1800fffc')
        qmp('cont')
        begin=time.monotonic()
        if args.early:
            hmp('log in_asm')
            while time.monotonic()-begin < min(12,args.seconds):
                raw=(dst/'uart0.log').read_bytes()
                if b'System startup OK' in raw:
                    (dst/'uart_at_get.log').write_bytes(raw)
                    note('first startup marker at',round(time.monotonic()-begin,4),'s, UART0 bytes',len(raw))
                    hmp('info registers')
                    hmp('info usernet')
                    http('probes_early.txt')
                    break
                time.sleep(.005)
            else: note('no startup marker observed within early GET window')
        for delay in sorted({0.02,0.25,1.0,args.seconds,*(range(3,int(args.seconds),5) if args.spi or args.nor else [])}):
            if args.early and time.monotonic()-begin>delay:continue
            time.sleep(max(0,begin+delay-time.monotonic()))
            hmp('info registers')
            if args.nor: note('t',delay,'UART0 bytes',(dst/'uart0.log').stat().st_size)
            if delay==0.02 and not args.mask_pic:hmp('log in_asm')
            if delay==0.25 and args.mask_pic:hmp('log in_asm')
        hmp('info pic')
        hmp('xp /2wx 0x15d1ab0')
        hmp('info network')
        hmp('info usernet')
        with (dst/'netstat.txt').open('wb') as f:
            for cmd2 in [['ss','-ltnp','sport','=',f':{port}'],['ss','-lunp','sport','=',f':{port}']]:
                note(shlex.join(cmd2))
                sp.run(cmd2,stdout=f,stderr=sp.STDOUT,timeout=3)
        http('probes.txt')
        hmp('info registers')
        hmp('xp /2wx 0x15d1ab0')
        qmp('quit')
    finally:
        signal.alarm(0)
        try:p.wait(timeout=2)
        except sp.TimeoutExpired:
            p.terminate()
            try:p.wait(timeout=2)
            except sp.TimeoutExpired:p.kill();p.wait()
        note('QEMU exit',p.returncode)
        os.close(keeper)
        thread.join(timeout=2)
        fifo.unlink(missing_ok=True)
        print((dst/'run.log').read_text(),(dst/'stderr.log').read_text())
