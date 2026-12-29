"""One full-system QEMU process with optional isolated loopback HTTP forwarding. Collect QMP samples and bounded trace."""
import os, socket, json, subprocess, sys, threading, time, shlex, signal
from pathlib import Path
base=Path.cwd()
work=base/'_work'
name=sys.argv[1]
cpu=sys.argv[2]
out=Path(os.environ.get('OUT',base/'out'))/name
assert (base/'out').resolve() in out.resolve().parents
out.mkdir(exist_ok=False)
args=['qemu-system-mips','-machine','malta','-cpu',cpu,'-m','256M','-accel','tcg','-smp','1','-display','none','-nic','none','-no-reboot','-monitor','none','-qmp','stdio','-S']
if name=='clock_net':
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    (out/'host_port.txt').write_text(str(port)+'\n')
    idx=args.index('-nic')
    args[idx:idx+2]=['-netdev',f'user,id=labnet,restrict=on,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
        '-device','pcnet,netdev=labnet','-object',f'filter-dump,id=labframes,netdev=labnet,file={out/"lab.pcap"}']
if name.startswith('clock'):
    args+=['-icount','shift=6,align=off,sleep=off','-rtc','clock=vm']
for fn in ['console.log','serial1.log','serial2.log']:
    args+=['-serial',f'file:{out/fn}']
if name.startswith(('clock_uart','clock_bsp','clock_long','clock_net')):
    args+=['-chardev',f'file,id=tx,path={out/"uart2000.log"}','-device','isa-serial,iobase=0x2000,irq=5,chardev=tx']
args+=['-kernel',str(work/(sys.argv[3] if len(sys.argv)>3 else 'boot.elf')),'-d','in_asm,int,guest_errors,unimp','-D','/dev/stderr']
(out/'cmd.txt').write_text(shlex.join(args)+'\n')
print(shlex.join(args),flush=True)
def handle(*a): raise KeyboardInterrupt
signal.signal(signal.SIGTERM,handle)
signal.signal(signal.SIGHUP,handle)
start=time.monotonic()
def trace(proc):
    total=0
    with (out/'qemu.log').open('wb') as log:
        while True:
            block=proc.stderr.read(65536)
            if not block: break
            if total<4194304: log.write(block[:4194304-total])
            total+=len(block)
    (out/'qemu.log.bytes').write_text(f'stderr_bytes={total} recorded_bytes={min(total,4194304)}\n')
proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(out/'pid.txt').write_text(str(proc.pid)+'\n')
reader=threading.Thread(target=trace,args=(proc,),daemon=True)
reader.start()
with (out/'qmp.jsonl').open('w') as transcript,(out/'monitor.txt').open('w') as monitor:
    def recv():
        line=proc.stdout.readline()
        if not line: raise EOFError('QEMU QMP closed')
        transcript.write(line.decode()); transcript.flush()
        return json.loads(line)
    def request(cmd,**kw):
        req={'execute':cmd,'arguments':kw}
        proc.stdin.write((json.dumps(req)+'\r\n').encode());proc.stdin.flush()
        while True:
            msg=recv()
            if 'event' not in msg: return msg
    def hmp(command):
        resp=request('human-monitor-command',**{'command-line':command})
        data=resp.get('return',str(resp))
        print(f'\n[{time.monotonic()-start:.4f} s] {command}\n{data}',file=monitor,flush=True)
        return data
    try:
        recv();request('qmp_capabilities')
        hmp('info mtree -f');hmp('info registers');hmp('xp /8wx 0x10000')
        if name not in ['malta24','pic']:
            hmp('o /b 0x21 0xff');hmp('o /b 0xa1 0xff');hmp('info pic')
        start=time.monotonic()
        request('cont')
        samples=[0.05,0.3,1]
        if name!='pic': samples+=[3,7]
        if name.startswith('clock'): samples+=[12,20]
        if name.startswith('clock_long'): samples+=[30,45,60,75,90,105,120]
        if name=='clock_net': samples+=[25,30,40,50]
        for delay in samples:
            time.sleep(max(0,start+delay-time.monotonic()))
            regs=hmp('info registers')
            print(delay,regs.strip().splitlines()[:2],flush=True)
            if delay==0.05: hmp('log in_asm')
            if name.startswith('clock'):
                hmp('xp /2wx 0x16e0fd0');hmp('xp /2wx 0x1fd00010')
                hmp('info jit')
            if name.startswith('clock_long'):
                hmp('xp /2wx 0x7000')
                if delay in (12,60,120):
                    hmp('info network')
                    ss=subprocess.run(['ss','-H','-lntup'],capture_output=True,text=True)
                    with (out/'ss.txt').open('a') as f:
                        print(f't={delay}s ss -H -lntup | filter pid={proc.pid}, returncode={ss.returncode}',file=f)
                        f.write(''.join(x for x in ss.stdout.splitlines(True) if f'pid={proc.pid},' in x))
                        f.write(ss.stderr)
            if name=='clock_net' and delay in (20,30,40):
                hmp('info network');hmp('info usernet')
                ss_args=['ss','-lntp',f'sport = :{port}']
                ss=subprocess.run(ss_args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                (out/f'ss-{delay}.txt').write_bytes(ss.stdout)
                if ss.returncode or f'pid={proc.pid},'.encode() not in ss.stdout:
                    print('Skipped GET: QEMU process does not own listener',flush=True)
                    continue
                curl=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','1','--max-time','3',
                      '-v','-i','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                print(delay,shlex.join(ss_args),shlex.join(curl),flush=True)
                with (out/f'curl-{delay}.txt').open('wb') as f:
                    result=subprocess.run(curl,stdout=f,stderr=subprocess.STDOUT,timeout=6)
                (out/f'curl-{delay}.exit').write_text(str(result.returncode)+'\n')
                hmp('info usernet')
        request('stop')
        hmp('info registers');hmp('info network');hmp('info pic');hmp('info mtree -f');hmp('info irq')
        request('quit')
        proc.wait(timeout=3)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        reader.join(timeout=4)
        (out/'exit.txt').write_text(str(proc.returncode)+'\n')
