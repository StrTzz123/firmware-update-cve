import os, sys, pathlib, subprocess as sp, socket, time, datetime, json, signal, shlex, re, hashlib, fcntl
P=pathlib.Path
base=P.cwd().resolve()
root=P.home()/'lab_runs/B14-08'
assert base in (root,root/'_work/replay')
W=base/'_work'
label=sys.argv[1]
assert re.fullmatch(r'[a-z0-9_-]+',label)
D=base/'out'/label
D.mkdir(exist_ok=True)
lock=(W/'vm.lock').open('w')
fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
def check():
 return [s for s in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if str(W)+'/' in s]
if check(): raise SystemExit('B14-08 VM already running')
sp.run(['bash','out/pack.sh',label],check=True)
with socket.socket() as sock:
 sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
kernel=P.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-m','768M','-smp','1',
 '-display','none','-monitor','none','-serial','stdio','-no-reboot','-kernel',str(kernel),'-initrd',str(W/'run.cpio.gz'),
 '-append','console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=7',
 '-netdev',f'user,id=lab,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
 '-device','virtio-net-device,netdev=lab']
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
info={'start_utc':now(),'host_port':port,'guest':'10.0.2.15:80','args':cmd,'probes':[]}
(D/'invocation.txt').write_text(shlex.join(cmd)+'\n')
log=D/'console.log'
def interrupted(*args): raise KeyboardInterrupt
for s in [signal.SIGTERM,signal.SIGHUP]: signal.signal(s,interrupted)
def probe(path,name):
 url='http://127.0.0.1:'+str(port)+path
 args=['curl','-q','--noproxy','*','--http1.1','-sS','--connect-timeout','2','--max-time','6','-i','-H','Connection: close',url]
 r=sp.run(args,capture_output=True)
 (D/(name+'.txt')).write_bytes(r.stdout)
 (D/(name+'.err')).write_bytes(r.stderr)
 head,sep,body=r.stdout.partition(b'\r\n\r\n')
 status=head.split(b'\r\n')[0].decode('latin1')
 rec={'utc':now(),'argv':args,'exit':r.returncode,'status':status,'file':name+'.txt','body_bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
 info['probes'].append(rec);print(rec,flush=True)
 return r.returncode==0 and status.startswith('HTTP/')
with log.open('wb') as out:
 p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=out,stderr=sp.STDOUT)
 try:
  info['pid']=p.pid;print(p.pid,port,flush=True)
  (D/'pid.txt').write_text(str(p.pid)+'\n')
  (D/'run.json').write_text(json.dumps(info,indent=2)+'\n')
  start=time.monotonic(); n=0; success=False
  while p.poll() is None and time.monotonic()-start < float(sys.argv[2]):
   time.sleep(1)
   data=log.read_bytes()
   if len(data)>12*1024*1024: break
   chunks=re.findall(b'=== B14-08 NETSTAT ===\r?\n(.*?)=== B14-08 ENDNET ===',data,re.S)
   if len(chunks)>n:
    n=len(chunks); latest=chunks[-1]
    (D/'netstat.txt').write_bytes(latest)
    print(round(time.monotonic()-start,1),n,latest[:230],flush=True)
    ready=b'B14-08 boot_finished=yes' in data
    if (re.search(rb':80\s+',latest) and (ready or n>=4)) or n==7:
     time.sleep(2)
     if p.poll()!=None: break
     host=sp.run(['ss','-lntp','sport','=',str(port)],capture_output=True)
     (D/'host_ss.txt').write_bytes(host.stdout+host.stderr)
     if str(p.pid).encode() in host.stdout and probe('/','probes' if not info['probes'] else 'retry'+str(n)):
      probe('/web/login.html','login')
      success=True
      if ready or n>=7: break
   if n==8 or b'Kernel panic' in data: break
  if not info['probes'] and p.poll() is None:
   host=sp.run(['ss','-lntp','sport','=',str(port)],capture_output=True)
   (D/'host_ss.txt').write_bytes(host.stdout+host.stderr)
   if str(p.pid).encode() in host.stdout: probe('/','probes')
 finally:
  if p.poll() is None:
   p.terminate()
   try: p.wait(timeout=5)
   except sp.TimeoutExpired: p.kill(); p.wait()
  info.update(end_utc=now(),qemu_rc=p.returncode,remaining=check())
  (D/'run.json').write_text(json.dumps(info,indent=2)+'\n')
  print('stopped',p.pid,p.returncode,info['remaining'],flush=True)
