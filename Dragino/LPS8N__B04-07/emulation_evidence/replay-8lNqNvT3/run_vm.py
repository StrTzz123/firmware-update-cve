"""One disposable QEMU process. Preserve both serial streams and local HTTP evidence."""
from pathlib import Path
import datetime, json, os, re, signal, shlex, socket, subprocess as sp, sys, time
base = Path.cwd()
d=base/'out'/sys.argv[1]
d.mkdir(exist_ok=True)
kernel = Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
def date():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port = sock.getsockname()[1]
cmd=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256M','-smp','1','-accel','tcg',
     '-nodefaults','-no-reboot','-display','none','-monitor','none',
     '-serial','file:'+str(d/'console.log'),'-serial','file:'+str(d/'observer.log'),
     '-kernel',str(kernel),'-initrd',str(base/'_work/guest.cpio'),
     '-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs loglevel=7 panic=0',
     '-nic',f'user,model=pcnet,restrict=on,net=10.130.1.0/24,host=10.130.1.2,hostfwd=tcp:127.0.0.1:{port}-10.130.1.1:80',
     '-nic','user,model=pcnet,restrict=on,net=10.0.3.0/24',
     '-pidfile',str(base/'_work/vm.pid')]
(d/'qemu.argv').write_text(shlex.join(cmd)+'\n')
report=dict(start=date(),host='127.0.0.1',host_port=port,guest='10.130.1.1',guest_port=80,probes=[])
def save():
    (d/'vm.json').write_text(json.dumps(report,indent=2)+'\n')
def serial(f):
    path = d/f
    return path.read_bytes() if path.exists() else b''
def get(path, name):
    url=f'http://127.0.0.1:{port}'+path
    argv=['curl','-q','--noproxy','*','-sS','-v','-i','--raw','--http1.1','--connect-timeout','3','--max-time','10','-H','Connection: close',url]
    start=date()
    p=sp.run(argv,capture_output=True,timeout=15)
    (d/(name+'.http')).write_bytes(p.stdout)
    (d/(name+'.trace')).write_bytes(p.stderr)
    status=p.stdout.split(b'\r\n')[0][:100].decode('latin1')
    report['probes'].append(dict(time=start,command=shlex.join(argv),exit=p.returncode,status=status,bytes=len(p.stdout),file=name+'.http'))
    save()
    print(name,p.returncode,status,flush=True)
    return p.stdout
def stop(sig,frame):
    raise KeyboardInterrupt
for sig in [signal.SIGHUP, signal.SIGTERM]:
    signal.signal(sig,stop)
start=time.monotonic()
with open(d/'qemu.log','wb') as qlog:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=qlog,stderr=sp.STDOUT)
    try:
        report['pid']=vm.pid
        save()
        print(date(),vm.pid,port,flush=True)
        while vm.poll() is None and time.monotonic()-start<144:
            if b'@@ collected' in serial('observer.log') or b'Kernel panic' in serial('console.log'):
                break
            time.sleep(1)
        if vm.poll() is None and b'Kernel panic' not in serial('console.log'):
            root=get('/','root')
            if b'URL=/home.html' in root:
                home=get('/home.html','home')
                if b'URL=/cgi-bin/home.has' in home:
                    get('/cgi-bin/home.has','home-cgi')
            while vm.poll() is None and time.monotonic()-start<180:
                if b'@@ finished' in serial('observer.log'):
                    break
                time.sleep(1)
            if vm.poll() is None:
                get('/','root-repeat')
    finally:
        if vm.poll() is None:
            report['stop']='SIGTERM'
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired:
                report['stop']='SIGKILL'
                vm.kill()
                vm.wait()
        report.update(end=date(),qemu_exit=vm.returncode,elapsed_s=round(time.monotonic()-start,2))
        raw=serial('observer.log')
        for k in ['netstat','processes','ip','routes','board','lan','logread','dmesg','modules','uptime','context','wan','links','arp','tcp','var','loopback','local_lan','rc_time']:
            parts=re.findall(rb'(?m)^@@ begin '+k.encode()+rb'\r?\n([\s\S]*?)^@@ end '+k.encode()+rb' rc=\d+',raw)
            if parts: (d/(k+'.txt')).write_bytes(parts[-1])
        report['observer_complete']=b'@@ finished' in raw
        report['outcome']='HTTP200' if any(p['status'].startswith('HTTP/1.1 200') for p in report['probes'] if p['file']=='root.http') else 'CheckLogs'
        save()
        print(report['outcome'],report['elapsed_s'],vm.returncode)
