#!/usr/bin/env python3
"""Offline Cortex-A9 boot from the included loader, snapshot OSE RAMLOG, test GET /."""
from pathlib import Path
import struct,json,os,subprocess,sys,socket,time,signal,shlex,threading,collections
B=Path.cwd()
W=B/'_work'
D=B/'out'/'net'
D.mkdir(exist_ok=True)
qmp=W/'monitor.sock'
qmp.unlink(missing_ok=True)
with socket.socket() as reserve:
    reserve.bind(('127.0.0.1',0))
    port=reserve.getsockname()[1]
(D/'host_port.txt').write_text(str(port)+'\n')
# Use a loopback-only hostfwd to the LAN IP used in the bundled examples.
# The attached Zynq GEM is distinct from the MDIO register model.
cmd=['qemu-system-arm','-name','B05-26-net','-no-user-config','-nodefaults',
     '-machine','xilinx-zynq-a9','-cpu','cortex-a9','-accel','tcg','-smp','2','-m','512M',
     '-no-reboot','-display','none','-monitor','none','-pidfile',str(W/'vm.pid'),
     '-serial','file:'+str(D/'zynq-uart.log'),'-chardev','file,id=lab16550,path='+str(D/'console.log'),
     '-S','-qmp','unix:'+str(qmp)+',server=on,wait=off',
     '-nic',f'user,id=labnet,restrict=on,ipv6=off,net=192.168.100.0/24,hostfwd=tcp:127.0.0.1:{port}-192.168.100.1:80',
     '-object','filter-dump,id=capture,netdev=labnet,file='+str(D/'labnet.pcap'),
     '-plugin',str(W/'mdio.so'),'-d','in_asm,guest_errors,unimp','-trace','serial_write']
def loader(spec):cmd.extend(['-device','loader,'+spec])
loader('file='+str(W/'rootfs/part3.bin')+',addr=0xf410100,force-raw=on')
loader('file='+str(B/'sample.fw')+',addr=0xf600000,force-raw=on')
loader('addr=0x2400c,data=1,data-len=1')
loader('file='+str(W/'rom.bin')+',addr=0x14000,force-raw=on')
# CPU0 initial SP and loader entry; CPU1 waits for the board's secondary release register.
for cpu,addr,words in [(0,0x1000,[0xe3a0d201,0xe51ff004,0x0f410100]),
                      (1,0x1800a200,[0xe59f000c,0xe5901000,0xe3510000,0x0afffffc,0xe59ff000,0xf1022224,0x3c040])]:
    for i,w in enumerate(words):loader(f'addr={addr+4*i:#x},data={w:#x},data-len=4')
    loader(f'addr={addr:#x},cpu-num={cpu}')
def check_http(label,proc):
    def run(argv,stem):
        (D/(stem+'.cmd')).write_text(shlex.join(argv)+'\n')
        result=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12)
        (D/(stem+'.stdout')).write_bytes(result.stdout)
        (D/(stem+'.stderr')).write_bytes(result.stderr)
        (D/(stem+'.exit')).write_text(str(result.returncode)+'\n')
        return result.stdout
    listener=run(['ss','-lntp',f'sport = :{port}'],'ss-'+label)
    if (f'pid={proc.pid},'.encode() not in listener or proc.poll() is not None):
        print('No matching local QEMU listener: skip GET',flush=True)
        return
    run(['curl','-q','--noproxy','*','-iv','--raw','--http1.1','--connect-timeout','2','--max-time','5',
         '-H','Host: 192.168.100.1','-H','Connection: close',f'http://127.0.0.1:{port}/'],'curl-'+label)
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
            for secs in [0,1,3,6,10,15,20]:
                if secs:
                    send('cont')
                    time.sleep(secs)
                    if secs in (10,20):
                        attempt='first' if secs==10 else 'last'
                        check_http(attempt, p)
                        (D/('usernet-'+attempt+'.txt')).write_text(hmp('info usernet'))
                    send('stop')
                r=hmp('info registers')
                print('after',secs,'s',r.split('R15=')[-1][:8],flush=True)
                reg.write('=== additional %.3fs ===\n'%secs+r+'\n')
                reg.write(hmp('x /10i 0x'+r.split('R15=')[1][:8])+'\n')
                reg.write('CPU1\n'+send('human-monitor-command',{'command-line':'info registers','cpu-index':1})[:300]+'\n')
                reg.flush()
        ss=subprocess.run(['ss','-H','-lnutp'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (D/'ss.log').write_bytes(b''.join(row for row in ss.stdout.splitlines(keepends=True) if ('pid=%s,'%p.pid).encode() in row))
        (D/'ss.stderr').write_bytes(ss.stderr)
        (D/'ss.exit').write_text(str(ss.returncode)+'\n')
        (D/'network-final.txt').write_text(hmp('info network')+hmp('info usernet'))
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
