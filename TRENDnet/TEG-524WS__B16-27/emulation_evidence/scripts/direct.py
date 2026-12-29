"""Check early boot on Malta without its -kernel PROM handoff. No disk or network."""
import json,sys,time,signal,subprocess,shlex,datetime
from pathlib import Path
w,v,d=Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3])
d.mkdir(parents=True,exist_ok=True)
blank=w/'blank.bin'
blank.write_bytes(b'\xff'*(4<<20))
cmd=['qemu-system-mips','-name','B16-27-raw'+v,'-M','malta','-cpu','4KEcR1','-m','128','-smp','1',
     '-accel','tcg','-nodefaults','-display','none','-no-reboot','-nic','none','-serial','file:'+str(d/'console.log'),
     '-bios',str(blank),'-device',f'loader,file={w}/{v}.kernel,addr=0x0,force-raw=on',
     '-device','loader,addr=0x80224000,cpu-num=0','-S','-monitor','stdio']
(d/'qemu.command').write_text(shlex.join(cmd)+'\n')
def shutdown(sig,frame):
    raise SystemExit(128+sig)
for s in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP): signal.signal(s,shutdown)
meta={'start':datetime.datetime.now(datetime.timezone.utc).isoformat(),'argv':cmd}
with (d/'qemu.stderr').open('wb') as err,(d/'monitor.log').open('wb') as mon:
    p=subprocess.Popen(cmd,cwd=w,stdin=subprocess.PIPE,stdout=mon,stderr=err)
    meta['pid']=p.pid
    try:
        for delay,request in [(0.3,'info registers\ncont'),(1.5,'info status\ninfo registers'),
                              (5,'stop\ninfo registers\nquit')]:
            time.sleep(delay)
            if p.poll() is not None: break
            p.stdin.write((request+'\n').encode())
            p.stdin.flush()
        try: p.wait(3)
        except subprocess.TimeoutExpired: pass
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        meta['qemu_exit']=p.returncode
        meta['end']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        (d/'vm.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(d,p.pid,p.returncode,flush=True)
