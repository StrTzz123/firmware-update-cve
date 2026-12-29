#!/usr/bin/env python3
"""Run one offline full-system ARM guest. Run from B05-26, with _work already populated."""
from pathlib import Path
import json, os, subprocess, sys, socket, time, signal, shlex, threading, collections
B=Path.cwd()
W=B/'_work'
mode=sys.argv[1]
assert mode in ('main','flat')
D=B/'out'/mode
D.mkdir(exist_ok=True)
qmp=W/'monitor.sock'
qmp.unlink(missing_ok=True)
(W/'loaded.bin').write_bytes((B/'sample.fw').read_bytes()[:256]+(W/'rootfs/part1.bin').read_bytes())
cmd=['qemu-system-arm','-name','B05-26-'+mode,'-no-user-config','-nodefaults','-machine', 'xilinx-zynq-a9' if mode!='flat' else 'none',
     '-cpu','cortex-a9','-accel','tcg','-smp','1','-m','512M','-no-reboot','-display','none','-nic','none','-monitor','none',
     '-serial','file:'+str(D/'console.log'),'-pidfile',str(W/'vm.pid'),'-S','-qmp','unix:'+str(qmp)+',server=on,wait=off',
     '-device','loader,file='+str(W/'loaded.bin')+',addr=0x30000,force-raw=on',
     '-device','loader,addr=0x1000,data=0xe3a0d201,data-len=4',
     '-device','loader,addr=0x1004,data=0xe51ff004,data-len=4',
     '-device','loader,addr=0x1008,data=0x30100,data-len=4',
     '-device','loader,addr=0x1000,cpu-num=0',
     '-d','in_asm,guest_errors,unimp,int']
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
        (D/'mtree.txt').write_text(hmp('info mtree'))
        with open(D/'registers.txt','w') as reg:
            for secs in [0,.15,.6,1.5,2]:
                if secs:
                    send('cont');time.sleep(secs);send('stop')
                r=hmp('info registers')
                print('after',secs,'s',r.split('R15=')[-1][:8],flush=True)
                reg.write('=== additional %.3fs ===\n'%secs+r+'\n')
                reg.write(hmp('x /10i 0x'+r.split('R15=')[1][:8])+'\n')
                reg.flush()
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
