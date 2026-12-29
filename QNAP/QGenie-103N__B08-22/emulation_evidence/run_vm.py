"""Run a single Malta VM, preserve serial bytes, issue only GET / on loopback."""
from pathlib import Path
import os, json, re, shlex, signal, socket, subprocess as sp, sys, time, datetime
out = Path(__file__).resolve().parent
work = out.parent/'_work'
dest = Path(os.getenv('B0822_OUTPUT', str(out)))/sys.argv[1]
dest.mkdir(exist_ok=True)
kernel = Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
def ts():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def stop(sig,frame):
    raise InterruptedError(sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
def save(name,data):
    (dest/name).write_bytes(data)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
cmd=['qemu-system-mipsel','-M','malta','-cpu','24Kf','-m','256','-display','none','-monitor','none','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(work/'root.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/init loglevel=7 panic=0',
     '-nic',f'user,model=pcnet,restrict=on,net=192.168.60.0/24,host=192.168.60.2,hostfwd=tcp:127.0.0.1:{port}-192.168.60.1:80',
     '-serial','stdio','-serial',f'file:{dest}/ttyS1.log']
curl=['curl','-q','--noproxy','*','--http1.1','--max-time','6','--connect-timeout','3','--raw','-i','-v','-sS',
      '-H','Host: 192.168.60.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
meta={'started':ts(),'vm_cmd':shlex.join(cmd),'curl_cmd':shlex.join(curl),'port':port,'guest':'192.168.60.1:80','curl_exit':None}
console=dest/'console.log'
def probe():
    meta['probe_time']=ts()
    st=sp.run(['ss','-lntp',f'sport = :{port}'],stdout=sp.PIPE,stderr=sp.STDOUT)
    save('host-ss.txt',st.stdout)
    if f'pid={vm.pid},'.encode() not in st.stdout:
        meta['probe_skipped']='forwarding socket not owned by this VM'
        return
    r=sp.run(curl,stdout=sp.PIPE,stderr=sp.PIPE)
    save('probes.txt',r.stdout)
    save('curl.stderr',r.stderr)
    meta.update(curl_exit=r.returncode,response_bytes=len(r.stdout),status=r.stdout.split(b'\r\n',1)[0][:100].decode('latin1'))
with console.open('wb',buffering=0) as log, (dest/'qemu.stderr').open('wb') as err:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    try:
        meta['pid']=vm.pid
        print(ts(),shlex.join(cmd),flush=True)
        deadline=time.monotonic()+(140 if sys.argv[1]=="auto" else 85)
        attempted=False
        while vm.poll() is None:
            data=console.read_bytes()
            if not attempted and b'=== PROBE NOW ===' in data:
                attempted=True
                probe()
            if b'=== COMPLETE ===' in data:
                meta['end_reason']='guest collection finished'
                break
            if time.monotonic()>deadline or len(data)>8*1024*1024:
                meta['end_reason']='time or output limit'
                if not attempted and b'[lab]' in data: probe()
                break
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=5)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta.update(ended=ts(),qemu_exit=vm.wait())
        save('run.json',(json.dumps(meta,indent=2)+'\n').encode())
        data=console.read_bytes()
        for section in [b'AUTO NETSTAT',b'FINAL NETSTAT',b'POST NETSTAT',b'DMESG',b'AUTO STATE',b'FINAL STATE',b'POST STATE']:
            start=b'=== '+section+b' BEGIN ==='
            end=b'=== '+section+b' END ==='
            m=re.search(re.escape(start)+rb'\r*\n(.*?)'+re.escape(end),data,re.S)
            if m:
                key=section.decode().lower().replace(' ','-').removeprefix('final-')
                save(key+'.txt',m[1])
        print(json.dumps(meta,indent=2),flush=True)
