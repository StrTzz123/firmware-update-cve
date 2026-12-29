"""Drive one isolated QEMU instance. All files are relative to the lab."""
import os,sys,time,subprocess as sp,json,signal,threading,shlex,re,hashlib
from pathlib import Path as P
name=sys.argv[1]
out=P("out/qt242")/name
out.mkdir(exist_ok=True)
rom=P(os.environ["ROM"]).relative_to(P.cwd())
memory=os.getenv('RAM','544M')
args=['qemu-system-arm','-M','none','-cpu','arm926','-accel','tcg,thread=single','-m',memory,'-smp','1','-nodefaults','-no-user-config','-display','none','-monitor','none','-serial','file:'+str(out/'console.log'),'-nic','none','-no-reboot','-S','-qmp','stdio','-device',f'loader,file={rom},addr=0x20000000,force-raw=on,cpu-num=0','-d',os.getenv('DEBUG','in_asm,guest_errors,unimp')]
args.extend(sys.argv[2:])
if os.getenv("LAB_FPGA"):
 for a in (0x30000006,0x50000004,0x70000004):
  args.extend(["-device",f"loader,addr={a:#x},data=0x5a6d,data-len=2"])
port=None
if os.getenv("LAB_EMAC"):
 from poc_forward import attach,probe
 port=attach(args,out)
if os.getenv("MEDIA"):
 from media import media
 media(args)
(out/'argv.sh').write_text(shlex.join(args)+'\n')
qlog=(out/'qmp.jsonl').open("w")
summary=(out/'state.txt').open('w')
def note(*a):
 print(*a,file=summary,flush=True)
def finish(*_):
 raise SystemExit(1)
for signum in (signal.SIGTERM,signal.SIGHUP,signal.SIGALRM): signal.signal(signum,finish)
signal.alarm(330)
proc=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,bufsize=0)
def drain():
 n=0
 with (out/'trace.log').open('wb') as f:
  while True:
   b=proc.stderr.read(65536)
   if not b:break
   if n<8*1024**2: f.write(b[:8*1024**2-n])
   n+=len(b)
 (out/'trace.bytes').write_text(str(n)+'\n')
thr=threading.Thread(target=drain,daemon=True)
thr.start()
def recv():
 line=proc.stdout.readline()
 if not line:raise EOFError('QEMU closed QMP, see trace.log')
 qlog.write(line.decode());qlog.flush()
 return json.loads(line)
def cmd(op,**kwargs):
 proc.stdin.write((json.dumps(dict(execute=op,arguments=kwargs))+'\n').encode())
 while True:
  res=recv()
  if 'event' in res:continue
  if 'error' in res:raise RuntimeError(res)
  return res['return']
def monitor(s):
 data=cmd('human-monitor-command',**{'command-line':s})
 note('>',s,'\n'+data.rstrip())
 return data
try:
 note(time.strftime('%FT%TZ',time.gmtime()),'pid',proc.pid,shlex.join(args))
 note(recv());cmd('qmp_capabilities')
 monitor('info mtree -f');monitor('info chardev');monitor('info network');monitor('info registers')
 monitor('xp /8wx 0x20000000')
 for step,delay in enumerate(map(float,os.getenv('DELAYS','0.05 0.4 1 2').split())):
  cmd('cont');ts=time.monotonic();time.sleep(delay);cmd('stop')
  note('sample',step,'elapsed',round(time.monotonic()-ts,4),cmd('query-status'))
  monitor('info registers')
  if step==0: monitor('log in_asm,unimp')
  if step==1:
   data=sp.run(['ss','-H','-lntup'],stdout=sp.PIPE,text=True,check=False)
   (out/'netstat.txt').write_text(''.join(l for l in data.stdout.splitlines(True) if 'pid='+str(proc.pid)+',' in l))
   note('ss -H -lntup filtered for this QEMU pid only, status=',data.returncode)
  monitor('xp /4wx 0x20181000')
  if step==2: monitor("xp /16wx 0xfffc4000")
 monitor('info network')
 if port:
  monitor("info usernet");cmd("cont")
  probe(port,proc,out,monitor);time.sleep(1.5);cmd("stop");monitor("info usernet")
 if os.getenv("LAB_SNAPSHOT"):
  from guestnet import snapshot
  with (out/'guestnet.txt').open('w') as f:
   try:snapshot(monitor,f)
   except Exception as exc:print('snapshot error',repr(exc),file=f)
 cmd('quit')
finally:
 try: proc.wait(timeout=2)
 except sp.TimeoutExpired:
  proc.terminate()
  try: proc.wait(timeout=2)
  except sp.TimeoutExpired:proc.kill();proc.wait()
 thr.join(2);signal.alarm(0)
 note('exit',proc.returncode,time.strftime('%FT%TZ',time.gmtime()))
 if proc.returncode: print((out/'trace.log').read_bytes()[:500])
