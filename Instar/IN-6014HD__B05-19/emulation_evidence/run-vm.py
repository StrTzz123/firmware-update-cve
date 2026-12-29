#!/usr/bin/env python3
import os, sys, subprocess as sp, time, signal, re, shlex, json
from pathlib import Path
from datetime import datetime,timezone
b = Path(os.environ['B'])
os.chdir(b)
out = b/'out'/sys.argv[1]
out.mkdir(exist_ok=True)
port = 18519
kernel = Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cmd = ['qemu-system-arm','-name','B05-19-in6014','-no-user-config','-nodefaults',
       '-machine','virt','-cpu','cortex-a15','-smp','1','-m','256M','-accel','tcg',
       '-no-reboot','-display','none','-monitor','none','-serial','file:'+str(out/'console.log'),
       '-netdev',f'user,id=lab,restrict=on,ipv6=off,net=192.168.0.0/24,hostfwd=tcp:127.0.0.1:{port}-192.168.0.158:80',
       '-device','virtio-net-device,netdev=lab,mac=52:54:00:05:19:01',
       '-kernel',str(kernel),'-initrd',str(b/'_work/initramfs.cpio.gz'),
       '-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init panic=-1 loglevel=7 '+sys.argv[2]]
def handle(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(sig,handle)
def timestamp():
    return datetime.now(timezone.utc).isoformat()
def save(name,data):
    (out/name).write_bytes(data)
def read_console():
    path=out/'console.log'
    return path.read_bytes() if path.exists() else b''
def capture_listeners():
    return sp.check_output(['ss','-H','-lntp','sport = :'+str(port)])
assert not capture_listeners(), 'host port already occupied'
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
save('probes.txt',b'')
save('host-ss.txt',b'')
records=[]
t0=time.monotonic()
with (out/'qemu.log').open('wb') as log, (out/'events.log').open('w') as events:
    def note(msg):
        print(timestamp(), '%.2fs'%(time.monotonic()-t0), msg,file=events,flush=True)
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    try:
        note('started pid='+str(proc.pid))
        milestones=['early','middle','late']
        while proc.poll() is None and time.monotonic()-t0<80:
            buf=read_console()
            if milestones and ('=== END NETSTAT '+milestones[0]+' ===').encode() in buf:
                phase=milestones.pop(0)
                listen=capture_listeners()
                with (out/'host-ss.txt').open('ab') as fp:
                    fp.write((timestamp()+' '+phase+'\n').encode()+listen)
                if ('pid='+str(proc.pid)+',').encode() not in listen:
                    note('skipping, no matching QEMU socket')
                    continue
                url='http://127.0.0.1:%s/'%port
                args=['curl','-q','--noproxy','*','--http1.1','--include','--raw','--verbose','--no-progress-meter',
                      '--connect-timeout','2','--max-time','4','-H','Host: 192.168.0.158','-H','Connection: close',url]
                note(phase+' '+shlex.join(args))
                res=sp.run(args,capture_output=True,timeout=8)
                save(phase+'.http',res.stdout)
                save(phase+'.curl.log',res.stderr)
                note(phase+' curl exit='+str(res.returncode)+' bytes='+str(len(res.stdout)))
                with (out/'probes.txt').open('ab') as fp:
                    fp.write((phase+' '+shlex.join(args)+'\n').encode()+res.stderr+res.stdout+('\ncurl exit=%d\n'%res.returncode).encode())
                records.append(dict(phase=phase,rc=res.returncode,bytes=len(res.stdout),status=res.stdout.split(b'\r\n')[0][:100].decode('latin1')))
            time.sleep(0.2)
    finally:
        if proc.poll() is None:
            note('requesting shutdown via TERM')
            proc.terminate()
            try: proc.wait(timeout=6)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        note('QEMU exit='+str(proc.returncode))
        buf=read_console()
        save('netstat.txt',b''.join(re.findall(rb'=== NETSTAT [^\r\n]+ ===.*?=== END NETSTAT [^\r\n]+ ===[\r\n]*',buf,re.S)))
        save('host-ss-after.txt',capture_listeners())
        (out/'http.json').write_text(json.dumps(records,indent=2)+'\n')
        print(out,proc.pid,proc.returncode,records,flush=True)

