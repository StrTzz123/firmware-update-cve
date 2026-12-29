"""One isolated big-endian MIPS VM per invocation, QMP on stdio only."""
import argparse, json, re, select, shlex, signal, socket, subprocess as sp, threading, time
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('mode',choices=['rom','system','bootstrap'])
parser.add_argument('--label')
parser.add_argument('--seconds',type=float,default=3.0)
parser.add_argument('--cpu',default='24Kf')
parser.add_argument('--machine',default='malta')
parser.add_argument('--mem',default='256M')
parser.add_argument("--mask-pic",action="store_true")
parser.add_argument('--wire',action='store_true')
parser.add_argument("--flash",action="store_true")
parser.add_argument('--chip-id',action='store_true')
parser.add_argument("--cmic",action="store_true")
parser.add_argument("--schan",action="store_true")
parser.add_argument("--raw-sys",action="store_true")
parser.add_argument("--http",action="store_true")
args=parser.parse_args()
if args.raw_sys and not args.schan or args.schan and not args.cmic or args.cmic and not args.flash or args.flash and not args.wire:
    parser.error('Use --wire --flash --cmic --schan --raw-sys in that sequence up to the desired board support level')
if args.http and args.seconds < 10:
    parser.error('Allow at least 10 s for the local HTTP trial')
label=args.label or args.mode
assert re.fullmatch(r'[a-z0-9_-]+',label)
od=Path('out')/label
od.mkdir(exist_ok=True)
src=Path('_work/unpacked')
def loader(file,paddr):
    return ['-device',f'loader,file={src}/{file}.bin,addr={paddr:#x},force-raw=on']
cmd=['qemu-system-mips','-name','B10-25-'+label,'-M',args.machine,'-cpu',args.cpu,'-m',args.mem,
     '-accel','tcg','-smp','1','-no-user-config','-nodefaults','-display','none','-monitor','none',
     '-no-reboot','-nic','none','-serial',f'file:{od}/console.log','-serial',f'file:{od}/serial1.log',
     '-S','-qmp','stdio','-d','in_asm,unimp,guest_errors,invalid_mem']
if args.machine=='malta': cmd+=['-bios',str(src/'rom.bin')]
else: cmd+=loader('rom',0x1fc00000)
if args.mode!='rom':
    name,pa=('system',0x8000) if args.mode=='system' else ('bootstrap',0x4000000)
    cmd+=loader(name,pa)+['-device',f'loader,addr={0x80000000+pa:#x},cpu-num=0']
if args.wire:cmd+=['-plugin','./_work/board.so'+(',flash=on' if args.flash else '')+(',chip=on' if args.cmic else '')+(',schan=on' if args.schan else '')+(',rawsys=on' if args.raw_sys else '')]
if args.chip_id:cmd+=['-device','loader,addr=0x08000178,data=0x0001b218,data-len=4,data-be=on']
if args.http:
    with socket.socket() as local:
        local.bind(('127.0.0.1',0))
        port=local.getsockname()[1]
    cmd[cmd.index('-nic'):cmd.index('-nic')+2]=[
        '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,'
                   f'hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80',
        '-device', 'pcnet,netdev=lan,mac=52:54:00:10:25:01']
    (od/'forward.txt').write_text(f'127.0.0.1:{port} -> 192.168.0.1:80 (test assumption only)\n')
(od/'command.txt').write_text(shlex.join(cmd)+'\n')
# Bounded raw QEMU stderr prefix. Drain excess bytes so the VM can always make progress.
limit=8*1024*1024
def reader():
    total=0
    with (od/'trace.log').open('wb') as log:
        while True:
            data=p.stderr.read(65536)
            if not data:break
            if total<limit: log.write(data[:limit-total])
            total+=len(data)
    (od/'trace.size').write_text(f'total={total} saved={min(total,limit)}\n')
def recv():
    while True:
        if not select.select([p.stdout],[],[],5)[0]: raise TimeoutError('QMP response')
        line=p.stdout.readline()
        if not line: raise RuntimeError('QMP EOF, see trace.log')
        obj=json.loads(line)
        if 'event' not in obj: return obj
def qmp(op,**kwargs):
    p.stdin.write((json.dumps(dict(execute=op,arguments=kwargs))+'\n').encode())
    r=recv()
    if 'error' in r: raise RuntimeError(r)
    return r['return']
def hmp(command):
    print('>>>',command,file=report)
    reply=qmp('human-monitor-command',**{'command-line':command})
    print(reply,file=report,flush=True)
    return reply
def leave(*_):
    raise SystemExit(128)
for sig in [signal.SIGTERM,signal.SIGHUP]: signal.signal(sig,leave)
with (od/'monitor.log').open('w') as report:
    print(time.strftime('%Y-%m-%dT%H:%M:%S%z'),shlex.join(cmd),file=report,flush=True)
    p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,bufsize=0)
    t=threading.Thread(target=reader,daemon=True)
    t.start()
    try:
        print('pid',p.pid,recv(),file=report)
        qmp('qmp_capabilities')
        hmp('info registers')
        hmp('xp /4wx 0x1fc00000')
        hmp('xp /4wx 0x8000')
        hmp('xp /4wx 0x4000000')
        if args.raw_sys:hmp('xp /4wx 0x1c080000')
        hmp('info mtree -f')
        hmp('info network')
        if args.mask_pic:
            for c in ("info pic","o /b 0x21 0xff","o /b 0xa1 0xff","i /b 0x21","i /b 0xa1"): hmp(c)
        qmp('cont')
        start=time.monotonic()
        times=[0.04,0.35,1.0]
        if args.http: times += [4,8,args.seconds-5]
        for at in sorted(set(times+[args.seconds])):
            time.sleep(max(0,start+at-time.monotonic()))
            qmp('stop')
            print('elapsed',time.monotonic()-start,file=report)
            regs=hmp('info registers')
            pc=re.search(r'pc=(0x[0-9a-fA-F]+)',regs)
            if pc:hmp('x /5i '+pc.group(1))
            if at==0.35:
                with (od/'netstat.txt').open('w') as nets:
                    print('server ss -H -lntup | filter by VM pid='+str(p.pid)+', guest not queried',file=nets,flush=True)
                    rows=sp.run(['ss','-H','-lntup'],capture_output=True,text=True)
                    nets.writelines(line for line in rows.stdout.splitlines(True) if f'pid={p.pid},' in line)
                    print(rows.stderr+'ss exit='+str(rows.returncode),file=nets)
            if args.http and at==args.seconds-5:
                hmp("info usernet")
                rows=sp.run(['ss','-H','-lntp','sport','=',str(port)],capture_output=True)
                (od/'ss.raw').write_bytes(rows.stdout)
                (od/'ss.stderr').write_bytes(rows.stderr)
                assert rows.returncode==0 and f'pid={p.pid},'.encode() in rows.stdout and f'127.0.0.1:{port}'.encode() in rows.stdout
            if at!=args.seconds:qmp('cont')
            if args.http and at==args.seconds-5:
                probe=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','4',
                       '--raw','-sSvi','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                (od/'curl.command').write_text(shlex.join(probe)+'\n')
                res=sp.run(probe,capture_output=True,timeout=7)
                (od/'curl.stdout').write_bytes(res.stdout)
                (od/'curl.stderr').write_bytes(res.stderr)
                (od/'curl.exit').write_text(str(res.returncode)+'\n')
                hmp('info usernet')
        hmp("xp /1wx 0x08000178")
        hmp("xp /2wx 0x118dd04")
        hmp("xp /1wx 0x1399080")
        hmp("xp /1wx 0xdea1b0")
        hmp("xp /4wx 0x1c080000")
        hmp("xp /1wx 0x1442960")
        hmp("xp /1wx 0x11a4300")
        hmp("info pic")
        qmp('quit')
        p.wait(timeout=3)
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=3)
            except sp.TimeoutExpired:p.kill();p.wait()
        t.join(5)
        print('pid',p.pid,'exit',p.returncode,file=report)
        print(label,'pid',p.pid,'exit',p.returncode)
