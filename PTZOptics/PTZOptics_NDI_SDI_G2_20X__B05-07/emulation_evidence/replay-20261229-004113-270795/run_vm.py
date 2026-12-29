"""Run one ARM guest, save its serial bytes and GET / evidence. No remote targets."""
import datetime,os,re,signal,socket,sys,subprocess as sp,time,shlex,json,shutil
from pathlib import Path
lab=Path(os.environ['LAB'])
work=lab/'_work'
out=Path(os.environ['OUT'])
mode=sys.argv[1]
assert mode in ('baseline','web','cold','minimal')
folder=out/mode
folder.mkdir(exist_ok=False)
console=folder/'console.log'
def stamp():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop_request(sig,frame):
    raise SystemExit(128+sig)
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]:
    signal.signal(sig,stop_request)
existing=sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout.splitlines()
if any(os.fsencode(lab)+b'/' in row for row in existing):sys.exit('Previous VM still active for this sample')
ip='192.168.100.88'
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
with socket.socket() as s1,socket.socket() as s2:
    s1.bind(('127.0.0.1',0))
    s2.bind(('127.0.0.1',0))
    ports={80:s1.getsockname()[1],443:s2.getsockname()[1]}
net='user,id=n0,restrict=on,ipv6=off,net=192.168.100.0/24,host=192.168.100.1,dhcpstart='+ip
net+=''.join(',hostfwd=tcp:127.0.0.1:%d-%s:%d'%(h,ip,g) for g,h in ports.items())
cmd=['qemu-system-arm','-name','B05-07-'+mode,'-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-m','512','-smp','1','-no-user-config','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel',str(kernel),'-initrd',str(work/(mode+'.cpio')),'-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1','-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:05:07:01']
(folder/'qemu.command').write_text(shlex.join(cmd)+'\n')
res={'mode':mode,'started':stamp(),'guest_ip':ip,'forwards_guest_to_host':ports,'requests':[]}
def save():
    (folder/'result.json').write_text(json.dumps(res,indent=2)+'\n')
def wait_serial(marker,delay):
    end=time.monotonic()+delay
    while time.monotonic()<end:
        if marker in console.read_bytes():return True
        if proc.poll() is not None:return False
        time.sleep(.25)
    return False
def probe(scheme,guest,label):
    if proc.poll() is not None:return
    host=ports[guest]
    args=['curl','-q','--noproxy','*','--silent','--show-error','--verbose','--http1.1','--include','--raw','--connect-timeout','3','--max-time','5','-H','Host: '+ip,'-H','Connection: close']
    if scheme=='https': args+=['--insecure']
    args+=[scheme+'://127.0.0.1:'+str(host)+'/']
    x=sp.run(args,capture_output=True)
    (folder/(label+'.raw')).write_bytes(x.stdout)
    (folder/(label+'.stderr')).write_bytes(x.stderr)
    head=x.stdout.split(b'\r\n',1)[0][:128].decode('latin1')
    res['requests'].append({'time':stamp(),'name':label,'command':shlex.join(args),'returncode':x.returncode,'bytes':len(x.stdout),'status':head})
    with (folder/'probes.txt').open('ab') as f:
        f.write(b'$ '+shlex.join(args).encode()+b'\n'+x.stdout+b'\n--- stderr ---\n'+x.stderr+b'\nexit='+str(x.returncode).encode()+b'\n\n')
    save()
(folder/'probes.txt').write_bytes(b'')
with console.open('wb') as serial,(folder/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    try:
        res['pid']=proc.pid
        save()
        res['snapshot_marker']=wait_serial(b'===B05-07:READY===',48)
        if proc.poll() is None:
            if shutil.which('ss'):
                h1,h2=ports.values()
                ss=sp.run(['ss','-ltnp',f'( sport = :{h1} or sport = :{h2} )'],capture_output=True)
                (folder/'host-ss.txt').write_bytes(ss.stdout+ss.stderr)
            probe('http',80,'http')
            probe('https',443,'https')
            res['final_marker']=wait_serial(b'===B05-07:DONE===',95 if mode=='cold' else 62 if mode=='minimal' else 18)
            if mode in ('web','cold','minimal'): probe('http',80,'http-final')
    finally:
        res['running_before_stop']=proc.poll() is None
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(4)
            except sp.TimeoutExpired:
                proc.kill()
        res['exitcode']=proc.wait()
        res['stopped']=stamp()
        save()
raw=console.read_bytes()
for key,rc in re.findall(rb'===B05-07:(\w+):BEGIN===\r*\n(.*?)===B05-07:END:\d+===',raw,re.S):
    (folder/(key.decode()+'.txt')).write_bytes(rc)
print(json.dumps(res,indent=2),flush=True)
