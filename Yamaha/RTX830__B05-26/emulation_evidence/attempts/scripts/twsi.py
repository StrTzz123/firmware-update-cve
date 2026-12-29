#!/usr/bin/env python3
"""Run one offline full-system ARM guest. Run from B05-26, with _work already populated."""
from pathlib import Path
import struct, json, os, subprocess, sys, socket, time, signal, shlex, threading, collections
B=Path.cwd()
W=B/'_work'
mode=sys.argv[1]
assert mode in ('storage','twsi')
D=B/'out'/mode
D.mkdir(exist_ok=True)
qmp=W/'monitor.sock'
qmp.unlink(missing_ok=True)
(W/'loaded.bin').write_bytes((B/'sample.fw').read_bytes()[:256]+(W/'rootfs/part1.bin').read_bytes())
cmd=['qemu-system-arm','-name','B05-26-'+mode,'-no-user-config','-nodefaults','-machine', 'xilinx-zynq-a9',
     '-cpu','cortex-a9','-accel','tcg','-smp','1','-m','512M','-no-reboot','-display','none','-nic','none','-monitor','none',
     '-serial','file:'+str(D/'console.log'),'-pidfile',str(W/'vm.pid'),'-S','-qmp','unix:'+str(qmp)+',server=on,wait=off',
     '-device','loader,file='+str(W/'loaded.bin')+',addr=0x30000,force-raw=on',
     '-device','loader,addr=0x1000,data=0xe3a0d201,data-len=4',
     '-device','loader,addr=0x1004,data=0xe51ff004,data-len=4',
     '-device','loader,addr=0x1008,data=0x30100,data-len=4',
     '-device','loader,addr=0x1000,cpu-num=0',
     '-d','in_asm,guest_errors,unimp']
if mode=='twsi':
    cmd[cmd.index('loader,addr=0x1008,data=0x30100,data-len=4')]='loader,addr=0x1008,data=0xf410100,data-len=4'
    cmd[cmd.index('loader,file='+str(W/'loaded.bin')+',addr=0x30000,force-raw=on')]='loader,file='+str(W/'rootfs/part3.bin')+',addr=0xf410100,force-raw=on'
    cmd+=['-device','loader,file='+str(B/'sample.fw')+',addr=0xf600000,force-raw=on',
          '-device','loader,addr=0x2400c,data=1,data-len=1']
cmd+=['-device','loader,file='+str(W/'rom.bin')+',addr=0x14000,force-raw=on','-plugin',str(W/'twsi.so')]
cmd[cmd.index('-smp')+1]='2'
cmd+=['-chardev','file,id=lab16550,path='+str(D/'uart.log')]
if mode=='twsi':
    # CPU1 polls the Armada CPU1 release address before branching to the firmware's own secondary entry
    cmd+=['-device','loader,addr=0x1800a200,data=0xe59f000c,data-len=4',
          '-device','loader,addr=0x1800a204,data=0xe5901000,data-len=4',
          '-device','loader,addr=0x1800a208,data=0xe3510000,data-len=4',
          '-device','loader,addr=0x1800a20c,data=0x0afffffc,data-len=4',
          '-device','loader,addr=0x1800a210,data=0xe59ff000,data-len=4',
          '-device','loader,addr=0x1800a214,data=0xf1022224,data-len=4',
          '-device','loader,addr=0x1800a218,data=0x3c040,data-len=4',
          '-device','loader,addr=0x1800a200,cpu-num=1']
else: cmd+=['-device','loader,addr=0x3c040,cpu-num=1']
(D/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
(D/'console.log').touch()
def log_capture(pipe):
    tail=collections.deque(maxlen=32768)
    count=0
    with open(D/'trace.log','wb') as out:
        while True:
            block=pipe.read1(65536)
            if not block: break
            if count<4000000: out.write(block[:4000000-count])
            count+=len(block)
            tail.append(block)
            if len(tail)>512: tail.popleft()
    (D/'trace_tail.log').write_bytes(b''.join(tail)[-128000:])
    (D/'trace.bytes').write_text(str(count)+'\n')
def abort(*args): raise SystemExit('interrupted')
for s in [signal.SIGHUP,signal.SIGINT,signal.SIGTERM]: signal.signal(s,abort)
with open(D/'monitor.log','wb') as m,open(D/'stdout.log','wb') as std:
    p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=std,stderr=subprocess.PIPE)
    try:
        print('QEMU pid',p.pid,flush=True)
        (D/'pid.txt').write_text(str(p.pid)+'\n')
        t=threading.Thread(target=log_capture,args=(p.stderr,),daemon=True)
        t.start()
        sock=socket.socket(socket.AF_UNIX)
        sock.settimeout(6)
        for _ in range(200):
            if p.poll() is not None: raise RuntimeError('qemu stopped before start')
            try: sock.connect(str(qmp)); break
            except (FileNotFoundError,ConnectionRefusedError):time.sleep(.05)
        stream=sock.makefile('rb')
        def recv():
            line=stream.readline()
            if not line: raise RuntimeError('QMP EOF')
            m.write(line); m.flush()
            return json.loads(line)
        def send(op,args={}):
            msg=json.dumps(dict(execute=op,arguments=args)).encode()+b'\n'
            m.write(b'>>> '+msg)
            sock.sendall(msg)
            while True:
                obj=recv()
                if 'error' in obj: raise RuntimeError(obj)
                if 'return' in obj: return obj['return']
        def hmp(command):return send('human-monitor-command',{'command-line':command})
        recv();send('qmp_capabilities')
        (D/'qom.txt').write_text(hmp('info qom-tree'))
        (D/'mtree.txt').write_text(hmp('info mtree'))
        (D/'network.txt').write_text(hmp('info network')+hmp('info usernet'))
        with open(D/'registers.txt','w') as reg:
            for secs in [0,1,2,4,6,8]:
                if secs:
                    send('cont');time.sleep(secs);send('stop')
                r=hmp('info registers')
                print('after',secs,'s',r.split('R15=')[-1][:8],flush=True)
                reg.write('=== additional %.3fs ===\n'%secs+r+'\n')
                reg.write(hmp('x /10i 0x'+r.split('R15=')[1][:8])+'\n')
                if True:
                    hmp('cpu 1')
                    reg.write('CPU1\n'+send('human-monitor-command',{'command-line':'info registers','cpu-index':1})[:300]+'\n')
                    hmp('cpu 0')
                reg.flush()
        ss=subprocess.run(['ss','-H','-lnutp'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (D/'ss.log').write_bytes(b''.join(row for row in ss.stdout.splitlines(keepends=True) if ('pid=%s,'%p.pid).encode() in row))
        (D/'ss.stderr').write_bytes(ss.stderr)
        (D/'ss.exit').write_text(str(ss.returncode)+'\n')
        def mem(addr,n):
            path=W/'read.bin'
            path.unlink(missing_ok=True)
            send('memsave',dict(val=addr,size=n,filename=str(path)))
            return path.read_bytes()
        with open(D/'snapshot.txt','w') as snap:
            for addr in [0x14300,0x24000,0x30000,0x30100,0x4d41e88,0xf410100,0x11ec058,0x04f2a8dc,0x04cf3d28,0xf1022224]:
                snap.write(hmp('xp /8wx 0x%x'%addr))
            snap.write(hmp('info tlb')[:2400])
            try:
                ptr=struct.unpack('<I',mem(0x04d41e88+0x14,4))[0]
                print('log pointer',hex(ptr))
                if 0x10000 < ptr < 0x1ffffff0:
                    head=mem(ptr,12)
                    end,start,capacity=struct.unpack('<III',head)
                    print('end,start,size',hex(end),hex(start),hex(capacity))
                    snap.write('ring at %#x, end %#x, start %#x, size %#x\n'%(ptr,end,start,capacity))
                    if 12<capacity<=0x1000000 and (end-start)&0xffffffff <= capacity-12:
                        data=mem(ptr+12,capacity-12)
                        out=bytearray()
                        for j in range((end-start)&0xffffffff):
                            out.append(data[((start+j)&0xffffffff)%(capacity-12)])
                        (D/'kernel.log').write_bytes(out)
            except (RuntimeError,OSError,ValueError,struct.error) as err:
                print('log capture:',err)
        send('quit')
        p.wait(timeout=4)
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=4)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        if 't' in locals():t.join(4)
        (D/'qemu.exit').write_text(str(p.returncode)+'\n')
        qmp.unlink(missing_ok=True)
