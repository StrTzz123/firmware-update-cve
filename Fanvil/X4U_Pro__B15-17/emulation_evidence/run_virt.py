#!/usr/bin/env python3
"""Run one local-only ARM VM and save serial output plus read-only Web UI checks."""
from pathlib import Path
import json, os, re, shlex, signal, socket, subprocess, sys, time
base = Path.home()/'lab_runs/B15-17'
os.chdir(base)
work = base/'_work'
fb = '--fb' in sys.argv
results = Path(os.environ.get('B15_RESULTS',base/'out'))
out = results/'framebuffer' if fb else results
if '--v1' in sys.argv: out = results/'fb_v1'
long_run = '--long' in sys.argv
if long_run: out = results/'native'
kernel = Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def processes():
    return subprocess.run(['pgrep','-a','qemu-system'], stdout=subprocess.PIPE).stdout
if str(work).encode() in processes():
    raise SystemExit('Already running in this workspace')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port = s.getsockname()[1]
console = out/'console.log'
console.write_bytes(b'')
cmd = ['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','512',
    '-accel','tcg','-display','none','-monitor','none','-no-reboot',
    '-serial','file:'+str(console),'-kernel',str(kernel),'-initrd',str(work/'virt.cpio.gz'),
    '-append','console=ttyAMA0,115200 rdinit=/init panic=1 loglevel=7',
    '-device','virtio-rng-device','-device','virtio-net-device,netdev=n0',
    '-netdev','user,id=n0,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:%d-192.168.1.%d:80'%(port,15 if fb else 179)]
if fb: cmd += ['-dtb',str(work/'simplefb.dtb')]
(out/'qemu.command').write_text(shlex.join(cmd)+'\n')
def stop(signum, frame):
    raise SystemExit('received signal %d'%signum)
for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig,stop)
def wait_for(marker,timeout):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if marker in console.read_bytes(): return True
        if vm.poll() is not None: raise RuntimeError('QEMU exited: %s'%vm.returncode)
        time.sleep(.35)
    return False
urls = {'index':'/','top':'/html/top.html','navigation':'/html/navi_gen.html',
        'status':'/cgi-bin/webconfig?page=status','upgrade':'/cgi-bin/webconfig?page=upgrade',
        'upgrade_html':'/html/upgrade.html'}
if fb: urls={'index':'/'}
def probe(tag=''):
    chk = []
    (out/'http').mkdir(exist_ok=True)
    with (out/(tag+'probes.txt')).open('wb') as raw:
        for name,path in urls.items():
            curl=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5',
                  '-sS','-i','--raw','http://127.0.0.1:%d%s'%(port,path)]
            r=subprocess.run(curl,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            (out/'http'/(tag+name+'.http')).write_bytes(r.stdout)
            (out/'http'/(tag+name+'.stderr')).write_bytes(r.stderr)
            raw.write(b'$ '+shlex.join(curl).encode()+b'\n'+r.stdout+b'\n'+r.stderr+
                      b'\n[exit %d]\n\n'%r.returncode)
            parts=re.split(br'\r?\n\r?\n',r.stdout,1)
            h=parts[0]
            body=parts[1] if len(parts)>1 else b''
            item=dict(path=path,exit=r.returncode,status=h.split(b'\r\n')[0][:150].decode('latin1'),body_bytes=len(body))
            if not fb and not path.startswith('/cgi-bin/'): 
                orig=work/'rootfs/webroot'/('index.html' if path=='/' else path[1:])
                item['matches_firmware']=body==orig.read_bytes()
            chk.append(item)
            print(item,flush=True)
    (out/(tag+'http_summary.json')).write_text(json.dumps(dict(host_port=port,guest_port=80,requests=chk),indent=2)+'\n')
def clients(tag):
    subprocess.run([sys.executable,str(base/'out/clients.py'),str(port),str(out),tag],check=True)
def splitlog():
    log=console.read_bytes()
    for kind,filename in [('STATE','state'),('NET','netstat')]:
        for phase in ('early','stock','web','final'):
            start=('<<<%s-%s>>>'%(kind,phase)).encode()
            end=('<<<END%s-%s>>>'%(kind,phase)).encode()
            m = re.search(re.escape(start)+b'\\r?\\n(.*?)'+re.escape(end),log,re.S)
            if m:
                suffix='' if phase=='web' else '_'+phase
                (out/(filename+suffix+'.txt')).write_bytes(m.group(1))
with (out/'qemu.log').open('wb') as log:
    vm=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
    try:
        print('PID',vm.pid,'127.0.0.1',port,flush=True)
        if fb and '--v1' not in sys.argv and wait_for(b'<<<NATIVE>>>',60):
            probe('early_')
        if not wait_for(b'<<<READY>>>',105):
            raise TimeoutError('No READY marker within 105 s')
        (out/'host_ss.txt').write_bytes(subprocess.run(['ss','-lntp','sport','=',':%d'%port],
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT).stdout)
        splitlog()
        if not fb or re.search(br':80\s', (out/'netstat_stock.txt').read_bytes()):
            probe()
        else:
            print('No native listener on port 80 in guest snapshot; no HTTP request sent.')
        if long_run: clients('mid_')
        elif fb and '--v1' not in sys.argv: clients('')
        if not wait_for(b'<<<END>>>',150 if long_run else 40): print('no final snapshot')
        elif fb:
            splitlog()
            if re.search(br':80\s',(out/'netstat_final.txt').read_bytes()):
                probe('final_')
                if long_run: clients('end_')
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=7)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        print('QEMU exit',vm.returncode,flush=True)
        splitlog()
        (out/'qemu_after_vm.txt').write_bytes(processes())
