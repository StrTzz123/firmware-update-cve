import sys, socket, re, os, shlex, time, json, subprocess as sp
from pathlib import Path
from vendor import check, work
from datetime import datetime, timezone
check()
def stamp(): return datetime.now(timezone.utc).isoformat()
d=Path("out")/sys.argv[1]
d.mkdir(exist_ok=True)
def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
h=free()
s=free()
while s==h: s=free()
ip='192.168.0.1'
net=f"user,id=lan,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{h}-{ip}:80,hostfwd=tcp:127.0.0.1:{s}-{ip}:443"
extra=sys.argv[1] in ('plus','final')
if extra:
    aux=free()
    while aux in (h,s): aux=free()
    net+=f",hostfwd=tcp:127.0.0.1:{aux}-{ip}:8080"
append="console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/preinit panic=-1 mma_heap=mma_heap_name0,miu=0,sz=0x8000000"
cmd=["qemu-system-arm","-name","B05-03-"+sys.argv[1],"-M","virt,highmem=off","-cpu","cortex-a15","-smp","2","-m","768M","-accel","tcg","-nodefaults","-no-user-config","-display","none","-monitor","none","-serial","stdio","-no-reboot","-kernel",str(Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"),"-initrd",str(work/"virt.cpio.gz"),"-append",append,"-netdev",net,"-device","virtio-net-device,netdev=lan,mac=52:54:00:05:03:01"]
(d/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
log=d/"console.log"
probes=[]
def curl(name,tls=False,path='/'):
    port=aux if name.startswith('static-') else s if tls else h
    url=('https' if tls else 'http')+f'://127.0.0.1:{port}'+path
    argv=['curl','-q','--noproxy','*','--http1.1','--max-time','6','-sS','-i','-H',f'Host: {ip}','-H','Connection: close','-H','Accept-Encoding: gzip']+(['-k'] if tls else [])+[url]
    r=sp.run(argv,stdout=sp.PIPE,stderr=sp.PIPE)
    (d/(name+'.http')).write_bytes(r.stdout)
    (d/(name+'.err')).write_bytes(r.stderr)
    header,_,body=r.stdout.partition(b'\r\n\r\n')
    first=header.split(b'\r\n')[0].decode('latin-1')[:100]
    probes.append(dict(time=stamp(),command=shlex.join(argv),output=name+'.http',error=name+'.err',rc=r.returncode,status=first,body_bytes=len(body)))
    (d/'requests.json').write_text(json.dumps(probes,indent=2)+'\n')
    print(name,r.returncode,first,len(body),r.stderr[:140],flush=True)
    return first,body
def report():
    raw=log.read_bytes()
    for lab,path in [(b'NETSTAT','netstat.txt'),(b'TASKS','ps.txt')]:
        chunks=re.findall(b'=== '+lab+b' ===\r*\n(.*?)=== END '+lab+b' ===',raw,re.S)
        (d/path).write_bytes(b'\n'.join(chunks))
    (d/"probes.txt").write_bytes(b''.join((d/item["output"]).read_bytes()+(d/item["error"]).read_bytes() for item in probes if 'asset' not in item['output']))
with log.open('wb') as serial,(d/'qemu.stderr').open('wb') as err:
    started=time.monotonic()
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    status=dict(start=stamp(),pid=p.pid,guest_ip=ip,host_port=h,https_host_port=s,observations=0)
    if extra: status['static_host_port']=aux
    (d/'state.json').write_text(json.dumps(status,indent=2))
    try:
        time.sleep(1)
        (d/'host-ss.txt').write_bytes(sp.run(['ss','-lntp',f'( sport = :{h} or sport = :{s} '+(f'or sport = :{aux} ' if extra else '')+')'],stdout=sp.PIPE,stderr=sp.STDOUT).stdout)
        while p.poll() is None and time.monotonic()-started<132:
            raw=log.read_bytes()
            n=raw.count(b'=== END SAMPLE ===')
            if n>status['observations']:
                status['observations']=n
                print('sample',n,stamp(),flush=True)
                if n in [2,3] or (n==1 and re.search(rb':80\s+',raw)):
                    head,body=curl('http-'+str(n))
                    _,secure=curl('https-'+str(n),True)
                    if n==3:
                        for tls,html in [(False,body),(True,secure)]:
                            if b'<title>birddog</title>' in html:
                                curl('asset-js',tls,'/assets/index-BIL6CNZl.js')
                                curl('asset-css',tls,'/assets/index-CvydbJKJ.css')
                                break
                if extra and n in (4,5):
                    curl('http-'+str(n))
                    curl('https-'+str(n),True)
                    head,body=curl('static-'+str(n))
                    if n==4 and ' 200 ' in head:
                        for path in re.findall(rb'(?:src|href)="(/[^"]+)"',body):
                            path=path.decode("ascii")
                            if re.fullmatch(r'/(assets|favicon)/[a-zA-Z0-9_.-]+',path):
                                curl('static-asset-'+path.split('/')[-1],False,path)
                report()
            if b'=== OBSERVATION DONE ===' in raw or b'Kernel panic' in raw: break
            time.sleep(0.4)
    finally:
        status.update(stop=stamp(),elapsed_s=round(time.monotonic()-started,2),stopped_by_runner=p.poll() is None)
        if p.poll() is None: p.terminate()
        try: p.wait(5)
        except sp.TimeoutExpired: p.kill(); p.wait()
        status['returncode']=p.returncode
        (d/'state.json').write_text(json.dumps(status,indent=2)+'\n')
        report()
        check()
        print(status,flush=True)
