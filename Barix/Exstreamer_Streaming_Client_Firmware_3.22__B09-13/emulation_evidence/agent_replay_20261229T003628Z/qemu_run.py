"""Run one guest at a time, no disk. All user networking is restricted to the lab."""
import datetime, json, os, re, resource, shlex, signal, struct, subprocess as sp, sys, time
from pathlib import Path
base=Path(__file__).resolve().parent.parent
out=base/'out'
if 'B09_REPLAY' in os.environ:
    dest=Path(os.environ['B09_REPLAY']).resolve()
    assert dest.parent==out and dest.name.startswith('replay-')
    out=dest
w=base/'_work'
src=w/'streaming_client_kit_v322_20220308'/'update_rescue'
os.chdir(base)
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def limit():
    resource.setrlimit(resource.RLIMIT_FSIZE,(16<<20,16<<20))
def stop_signal(*args):
    raise KeyboardInterrupt()
signal.signal(signal.SIGTERM,stop_signal)
signal.signal(signal.SIGHUP,stop_signal)

def run(name):
    assert name in ('serial','spb','reset') or (name.split('-')[0] in ('stream','rupdate','ram') and name.count('-')<=1 and name.isascii() and name.replace('-','').isalnum())
    d=out/name
    d.mkdir(exist_ok=True)
    bios=w/(name+'.bios')
    args=['qemu-system-i386','-name','B09-13-'+name,'-machine','isapc','-cpu','486','-accel','tcg,thread=single',
        '-m','16M','-nodefaults','-no-user-config','-display','none','-monitor','none','-no-reboot',
        '-nic','none','-parallel','none','-serial','file:'+str(d/'console.log'),
        '-chardev','file,id=tx,path='+str(d/'tx-ff84.log'),'-device','isa-debugcon,iobase=0xff84,chardev=tx',
        '-qmp','stdio','-S','-bios',str(bios),'-d','in_asm,cpu_reset','-D',str(d/'trace.log')]
    mode=name.split('-')[0]
    if name.endswith('-gpio'):
        args+=['-chardev','null,id=gpio','-device','isa-debugcon,iobase=0xff7b,readback=0xfb,chardev=gpio']
    variant=name.split('-')[-1]
    net=variant in ('net','lan','dma','pic','flash','web','final','chain')
    board=variant in ('kit','board','cold','released','alias','chain') or net
    if net:
        import network
        network.add(args,d)
        if variant in ('flash','web','final','chain'):
            # Shadow the original WEB05 in guest RAM. The ROM loader reads the same bytes as in RST1.
            args+=['-device',f'loader,file={src}/streamapp.cob,addr=0x40000,force-raw=on']
    if variant in ('web','final'):
        args+=['-device',f'loader,file={w}/flash.bin,addr=0xc00000,force-raw=on']
    if board:
        sockpath=Path('_work/board.sock')
        args+=['-gdb','unix:'+str(sockpath)+',server=on,wait=off']
    if board or name.endswith('-io'):
        args+=['-chardev','null,id=uartstat','-device','isa-debugcon,iobase=0xff82,readback=0x40,chardev=uartstat',
               '-chardev','null,id=reg','-device','isa-serial,iobase=0xff7a,irq=5,chardev=reg']
    rom=(src/'UNIFULL.SPB').read_bytes()
    assert len(rom)==0xf800
    if variant in ('cold','released','alias','chain'):
        bios.write_bytes(b'\xff'*2048+rom)
        image=w/'cold_body.bin'
        image.write_bytes(rom[0x100:])
        args+=['-device',f'loader,file={image},addr=0x80000,force-raw=on',
               '-device',f'loader,file={w}/flash.bin,addr=0xc00000,force-raw=on']
        if variant in ('alias','chain'):
            args+=['-device',f'loader,file={src}/stream.rom,addr=0xc0000,force-raw=on']
    elif name=='reset':
        # Align the final 16 bytes of the SPB with the PC reset vector. Test only.
        bios.write_bytes(b'\xff'*2048+rom)
    else:
        if mode=='ram':
            # RAM handoff per blserial.bin. Map 0x030000 to 3000:0 on PC x86.
            image=w/'ram_loader.bin'
            image.write_bytes((src/'blserial.bin').read_bytes()[32:])
            seg,ip=0x3000,struct.unpack_from('<H',image.read_bytes(),6)[0]
        elif name=='serial':
            image=src/'blserial.bin'
            seg,ip=0x2000,0
        elif name=='spb':
            image=w/'spb_body.bin'
            image.write_bytes(rom[0x100:0xc000])
            seg,ip=0x8000,struct.unpack_from('<H',rom,0x106)[0]
        else:
            image=src/({'stream':'stream.rom','rupdate':'rupdate.rom'}[mode])
            seg,ip=0x1000,struct.unpack_from('<H',image.read_bytes(),6)[0]
        # CLI; CLD; XOR SP,SP; MOV SS,SP; MOV DX,FFFF; JMP FAR seg:ip
        # Stub is in a separate synthetic BIOS. Keep every payload byte unchanged.
        stub=bytes.fromhex('fa fc 31 e4 8e d4 ba ff ff ea')+struct.pack('<HH',ip,seg)
        bios.write_bytes(b'\xff'*65520+stub.ljust(16,b'\xff'))
        args+=['-device',f'loader,file={image},addr=0x{seg*16:x},force-raw=on']
    (d/'qemu.cmd').write_text(shlex.join(args)+'\n')
    with (d/'qemu.log').open('wb') as err,(d/'qmp.jsonl').open('wb') as raw,(d/'monitor.txt').open('w') as mon:
        print(now(),name,flush=True)
        p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err,preexec_fn=limit)
        print(now(),'pid',p.pid,file=mon,flush=True)
        def read():
            while True:
                line=p.stdout.readline()
                if not line: raise EOFError('QEMU stdout closed')
                raw.write(line);raw.flush()
                obj=json.loads(line)
                if 'event' not in obj: return obj
        def qmp(op,**extra):
            req={'execute':op}
            if extra: req['arguments']=extra
            p.stdin.write(json.dumps(req).encode()+b'\n');p.stdin.flush()
            obj=read()
            if 'error' in obj: raise ValueError(obj)
            return obj['return']
        def hmp(cmd):
            result=qmp('human-monitor-command',**{'command-line':cmd})
            print(now(),cmd,'\n',result.rstrip(),file=mon,flush=True)
            return result
        try:
            read();qmp('qmp_capabilities')
            hmp('info network');hmp('info chardev');hmp('info mtree -f')
            hmp('xp /16bx 0xfffffff0')
            if variant in ('final','chain'):
                for page in [0xc00000,0xc10000,0xc20000,0xc40000,0xc50000,0xce0000,0xff0100]:
                    hmp('xp /16bx %s'%hex(page))
            if variant in ('alias','chain'): hmp('xp /16bx 0xc0000')
            if name=='reset': hmp('xp /8bx 0xff010')
            if net: port=network.config(hmp,d)
            if board:
                from board import exercise
                exercise(sockpath,mode,(src/'config.bin').read_bytes(),d,qmp,hmp,variant)
            else:
                qmp('cont')
            start=time.monotonic()
            schedule=([0.07,0.40,2.0,5.0] if board else [0.07,0.40,1.0,2.0])
            if net: schedule=[0.07,0.40,2.0,7.0,15.0,25.0]
            if variant in ('dma','pic','flash','web','final','chain'): schedule=[0.07,0.40,2.0]
            for t in schedule:
                time.sleep(max(0,start+t-time.monotonic()))
                qmp('stop')
                regs=hmp('info registers')
                ip=int(re.search(r'EIP=([0-9a-f]+)',regs,re.I)[1],16)
                cs=int(re.search(r'CS =.... ([0-9a-f]+)',regs,re.I)[1],16)
                hmp(f'xp /16bx 0x{cs+ip:x}')
                hmp('xp /8hx 0x88')
                if variant in ('final','chain') and t==0.40: hmp('xp /4bx 0xc18')
                if net and t in (0.40,7,15,25):
                    hmp('info usernet');hmp('info pic');hmp('xp /4hx 0x30')
                    hmp('xp /64hx '+('0xcb0' if mode=='stream' else '0x1400'))
                    hmp('i /h 0x9810')
                    hmp('xp /32bx 0xf000'); hmp('xp /32bx 0xf0000')
                    hmp('xp /32bx 0x30000')
                if t==0.40:
                    result=sp.run(['ss','-H','-lntup'],stdout=sp.PIPE,stderr=sp.PIPE,check=True)
                    lines=[ln for ln in result.stdout.splitlines(keepends=True) if f'pid={p.pid},'.encode() in ln]
                    (d/'netstat.txt').write_bytes(b''.join(lines))
                    print('ss -H -lntup filtered for pid=%d, matches=%d'%(p.pid,len(lines)),file=mon)
                qmp('cont')
                if net and t in (7,25): network.probe(port,d,int(t))
            qmp('quit')
        except (EOFError,BrokenPipeError) as e:
            print(now(),str(e),file=mon)
        finally:
            try: p.wait(timeout=2)
            except sp.TimeoutExpired:
                p.terminate()
                try: p.wait(timeout=2)
                except sp.TimeoutExpired:
                    p.kill();p.wait()
            print(now(),name,'pid',p.pid,'exit',p.returncode,flush=True)
            print(now(),'exit',p.returncode,file=mon)
        if p.returncode: print((d/'qemu.log').read_text()[:500])
for case in sys.argv[1:]:
    run(case)
