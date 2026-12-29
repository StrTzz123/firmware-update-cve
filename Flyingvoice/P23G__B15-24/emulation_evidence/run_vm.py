"""Run one foreground QEMU child. Close and reap it even if collection fails."""
import datetime, json, os, signal, socket, subprocess as sp, sys, time, shlex, re
from pathlib import Path
b=Path.home()/'lab_runs/B15-24'
w=b/'_work'
mode=sys.argv[1]
d=b/'out'/mode
d.mkdir(exist_ok=True)
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def interrupt(*args):
    raise InterruptedError()
for s in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):
    signal.signal(s, interrupt)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
kernel=Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
console=d/'console.log'
events=d/'guest.log'
args=['qemu-system-mipsel','-M','malta','-cpu','24Kf','-accel','tcg','-m','256','-display','none','-monitor','none','-no-reboot',
    '-kernel',str(kernel),'-initrd',str(w/(mode+'.cpio.gz')),'-append','console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=0 loglevel=7',
    '-serial','file:'+str(console),'-serial','file:'+str(events),
    '-nic',f'user,model=pcnet,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
    '-pidfile',str(w/'vm.pid')]
(d/'qemu.cmd').write_text(shlex.join(args)+'\n')
meta={'start_utc':now(),'mode':mode,'host_port':port,'guest':'10.0.2.15:80','probes':[]}
def status():
    (d/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def probe():
    number=len(meta['probes'])+1
    cmd=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','4','-i','-sS','--http1.1','-H','Host: 10.0.2.15','-H','Connection: close',f'http://127.0.0.1:{port}/']
    res=sp.run(cmd,capture_output=True)
    raw=res.stdout+res.stderr
    (d/f'curl-{number}.txt').write_bytes(raw)
    with (d/'probes.txt').open('ab') as fh:
        fh.write(f'\n{now()} $ {shlex.join(cmd)}\n'.encode()+raw+f'\nexit={res.returncode}\n'.encode())
    entry={'utc':now(),'exit':res.returncode,'bytes_stdout':len(res.stdout),'result':raw[:140].split(b'\n')[0].strip().decode('latin1')}
    meta['probes'].append(entry)
    print(mode,entry,flush=True)
    status()
(d/'probes.txt').write_bytes(b'')
with (d/'qemu.stderr.log').open('wb') as err, (d/'host-ss.txt').open('wb') as ss:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=err,cwd=w)
    try:
        meta['pid']=vm.pid
        status()
        print(mode, 'pid', vm.pid, 'forward',port,flush=True)
        start=time.monotonic()
        last=0
        while time.monotonic()-start < (95 if mode=="native" else 190) and vm.poll() is None:
            time.sleep(1)
            data=events.read_bytes() if events.exists() else b''
            n=data.count(b'[LAB] snapshot complete')
            if n>last and vm.poll() is None:
                ss.write((now()+'\n').encode()); ss.flush()
                sp.run(['ss','-lntp',f'sport = :{port}'],stdout=ss,stderr=ss)
                probe()
                last=n
            if b'[LAB] finished' in data: meta['stop']='finished'; break
            if console.exists() and b'Kernel panic' in console.read_bytes()[-8192:]:
                time.sleep(2); meta['stop']='panic'; break
        if 'stop' not in meta: meta['stop']='exit' if vm.poll()!=None else 'timeout'
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta['qemu_exit']=vm.returncode
        meta['end_utc']=now()
        status()
        if events.exists():
            blocks=re.findall(rb'=== netstat begin ===\r?\n(.*?)=== netstat end ===',events.read_bytes(),re.S)
            (d/'netstat.txt').write_bytes(b'\n'.join(blocks))
        with (d/'after.txt').open('wb') as f: sp.run(['pgrep','-a','qemu-system'],stdout=f)
        print(mode, meta.get('stop'), 'reaped',vm.pid,vm.returncode,flush=True)
