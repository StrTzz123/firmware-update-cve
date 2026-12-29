"""Run a single snapshot guest, collect serial evidence and probe the loopback forward."""
import json,os,re,shlex,signal,socket,subprocess as sp,sys,time
from pathlib import Path
w=Path('_work').resolve()
o=Path('out').resolve()
tag=sys.argv[1]
cpu=sys.argv[2]
duration=int(sys.argv[3])
def output(stem,ext):
    return o/(stem+tag+'.'+ext)
def stop(sig,ctx): raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT): signal.signal(sig,stop)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
kernel=next((w/'linux/boot').glob('vmlinux-*'))
cmd=['qemu-system-riscv64','-M','virt','-accel','tcg','-m','1024M','-smp','1','-cpu',cpu,
     '-display','none','-serial','stdio','-monitor','none','-no-reboot','-bios','default',
     '-kernel',str(kernel),'-initrd',str(w/'ram.gz'),'-append',
     'console=ttyS0,115200 earlycon=sbi loglevel=7 rdinit=/init panic=3 net.ifnames=0 root=/dev/vda2 rw',
     '-drive',f'file={w}/disk.img,if=none,format=raw,snapshot=on,id=d0','-device','virtio-blk-device,drive=d0',
     '-device','virtio-rng-device','-netdev',f'user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
     '-device','virtio-net-device,netdev=n0']
log=output('console','log')
meta={'cmd':shlex.join(cmd),'boot_time_utc':time.strftime('%FT%TZ',time.gmtime()),'host_port':port,'guest':'10.0.2.15:80','probes':[]}
def save():
    output('vm','json').write_text(json.dumps(meta,indent=2)+'\n')
def probe(idx,path='/'):
    url='http://127.0.0.1:'+str(port)+path
    curl=['curl','-q','--noproxy','*','--http1.1','--raw','-sS','-i','-v','--max-time','7','-H','Connection: close',url]
    rsp=sp.run(curl,capture_output=True)
    output('response'+str(idx),'http').write_bytes(rsp.stdout)
    output('curl'+str(idx),'log').write_bytes(rsp.stderr)
    meta['probes'].append({'command':shlex.join(curl),'rc':rsp.returncode,'elapsed_s':round(time.monotonic()-start,1),
        'first_line':rsp.stdout.split(b'\r\n',1)[0][:100].decode('latin1'),'bytes':len(rsp.stdout)})
    with output('probes','txt').open('ab') as f:
        f.write(b'$ '+shlex.join(curl).encode()+b'\n'+rsp.stderr+b'\n'+rsp.stdout+b'\n')
    save()
def collect():
    data=log.read_bytes()
    for key,stem in [(b'SOCKETS','netstat'),(b'STATE','state')]:
        parts=re.findall(rb'\[B12\] '+key+rb'_BEGIN\r*\n(.*?)\[B12\] '+key+rb'_END',data,re.S)
        output(stem,'txt').write_bytes(b''.join(parts))
    return data
start=time.monotonic()
output('probes','txt').write_bytes(b'')
with log.open('wb') as out:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=out,stderr=sp.STDOUT)
    try:
        meta['pid']=vm.pid
        save()
        i=0
        while time.monotonic()-start < duration and vm.poll() is None:
            time.sleep(1)
            data=log.read_bytes()
            if data.count(b'[B12] SOCKETS_END')>i:
                i+=1
                collect()
                h=sp.run(['ss','-lntp',f'sport = :{port}'],capture_output=True)
                output('host-ss','txt').write_bytes(h.stdout+h.stderr)
                probe(i)
            if b'[B12] DONE' in data:
                meta['stop']='reports completed'
                break
        if vm.poll() is None and not i and b'[B12] switch_root' in log.read_bytes():
            probe(1)
        meta.setdefault('stop','guest exit' if vm.poll() is not None else 'deadline')
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta['rc']=vm.returncode
        meta['duration_s']=round(time.monotonic()-start,1)
        save()
        collect()
print(json.dumps(meta,indent=2))
