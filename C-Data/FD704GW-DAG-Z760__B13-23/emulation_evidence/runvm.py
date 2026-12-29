"""Launch one local, isolated full-system guest, capture serial and query GET / only."""
import socket, subprocess as sp, os, sys, shlex, signal, re, time, json, datetime
from pathlib import Path
W, O, K = (Path(os.environ[s]) for s in ('W','OUT','KDIR'))
label = sys.argv[1]
assert re.fullmatch('[a-z0-9]+',label)
d=O/label
d.mkdir(exist_ok=True)
log=d/'console.log'
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(a,b):
    raise SystemExit(128+a)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(sig, stop)
def get_pids():
    p=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
    return [s for s in p.stdout.splitlines() if str(W)+'/' in s]
assert not get_pids(), 'another VM for this sample is active'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
args=['/usr/bin/qemu-system-arm','-M','virt,highmem=off','-accel','tcg','-cpu','cortex-a15',
      '-m','512M','-smp','1' if label in ('native','virt') else '2','-display','none','-monitor','none','-serial','stdio','-no-reboot',
      '-kernel',str(K/'vmlinuz-6.1.0-50-armmp'),'-initrd',str(W/'root.cpio.gz'),
      '-append','console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7 labmode='+label,
      '-netdev','user,id=n0,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:%s-10.0.2.15:80'%port,
      '-device','virtio-net-device,netdev=n0']
(d/'qemu.txt').write_text(shlex.join(args)+'\n')
probes={}
t=time.monotonic()
info={'start':now(),'mode':label,'port':port,'guest':'10.0.2.15:80','probes':probes}
def save():
    (d/'run.json').write_text(json.dumps(info,indent=2)+'\n')
with log.open('wb') as console, (d/'qemu.stderr').open('wb') as err, (d/'probes.txt').open('wb') as transcript, (d/'ss.txt').open('wb') as ss:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=console,stderr=err)
    try:
        info['pid']=vm.pid
        save()
        print(now(),label,vm.pid,port,flush=True)
        while vm.poll() is None and time.monotonic()-t < (130 if label in ("native","virt") else 200):
            data=log.read_bytes()
            if len(data)>24*1024*1024:
                info['limit']='serial log size'
                break
            for stage in re.findall(rb'=== PROBE ([a-z0-9]+) ===',data):
                name=stage.decode()
                if name in probes: continue
                listen=sp.run(['ss','-ltnp','sport = :%s'%port],stdout=sp.PIPE,stderr=sp.STDOUT).stdout
                ss.write(listen); ss.flush()
                if ('pid=%d,'%vm.pid).encode() not in listen:
                    probes[name]={'skipped':'no matching QEMU socket'}
                    continue
                cmd=['curl','-q','--noproxy','*','-sv','--raw','-i','--connect-timeout','2','--max-time','5',
                     '-H','Host: 192.168.0.1','-H','Connection: close','http://127.0.0.1:%d/'%port]
                r=sp.run(cmd,capture_output=True,timeout=8)
                (d/(name+'.curl.raw')).write_bytes(r.stdout)
                (d/(name+'.curl.log')).write_bytes(r.stderr)
                transcript.write(('\n=== %s %s ===\n%s\n'%(name,now(),shlex.join(cmd))).encode()+r.stderr+r.stdout+('\n[curl exit=%d stdout=%d bytes]\n'%(r.returncode,len(r.stdout))).encode())
                transcript.flush()
                probes[name]={'time':now(),'rc':r.returncode,'response_bytes':len(r.stdout)}
                print(name,probes[name],flush=True)
                save()
            if b'=== B13 DONE ===' in data:
                info['observations_complete']=True
                break
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        info.update(end=now(),elapsed=round(time.monotonic()-t,2),qemu_rc=vm.returncode,remaining=get_pids())
        save()
        print(now(),info,flush=True)
data=log.read_bytes()
with (d/'netstat.txt').open('wb') as net:
    for m in re.finditer(rb'=== NETSTAT ([a-z0-9]+) ===.*?=== ENDNET \1 ===\r?\n',data,re.S):
        net.write(m.group())
assert not info['remaining']
