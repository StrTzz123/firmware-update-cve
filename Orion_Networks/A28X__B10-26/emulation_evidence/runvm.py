"""Start one isolated full-system guest and record loopback-only GET /."""
import os,sys,subprocess as sp,time,socket,signal,shlex,shutil,re
from pathlib import Path
W=Path(os.environ['W'])
O=Path(os.environ['O'])
K=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
name,mode,duration=sys.argv[1:4]
assert re.fullmatch('[a-z0-9_-]+',name) and re.fullmatch('[a-z0-9_-]+',mode)
D=O/name
D.mkdir(exist_ok=True)
def port():
    s=socket.socket(); s.bind(('127.0.0.1',0)); return s
socks={k:port() for k in [80,443]}
ports={k:v.getsockname()[1] for k,v in socks.items()}
net='user,model=pcnet,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,dhcpstart=192.168.0.15'
for g,h in ports.items(): net+=f',hostfwd=tcp:127.0.0.1:{h}-192.168.0.1:{g}'
cmd=['/usr/bin/qemu-system-mips','-name','B10-26-'+name,'-M','malta','-cpu','24Kf','-accel','tcg','-m','256','-smp','1','-display','none','-monitor','none','-no-user-config','-no-reboot','-kernel',str(K),'-initrd',str(W/'image.cpio'),'-append','console=ttyS0,115200 rdinit=/lab/boot panic=-1 loglevel=7 labmode='+mode,'-nic',net,'-serial','file:'+str(D/'console.log'),'-serial','file:'+str(D/'observe.log')]
def stamp(): return time.strftime('%Y-%m-%dT%H:%M:%S%z')
def stop(sig,frame): raise SystemExit(128+sig)
for s in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]:signal.signal(s,stop)
with (D/'vm.log').open('w',buffering=1) as log,(D/'qemu.stderr.log').open('wb') as err,(D/'probes.txt').open('wb') as probes,(D/'ss-host.txt').open('wb') as ss:
    print(stamp(),shlex.join(cmd),file=log)
    for sock in socks.values():sock.close()
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err,cwd=W)
    try:
        print('PID',proc.pid,'forward guest -> host',ports,file=log)
        start=time.monotonic()
        until=start+int(duration)
        checks=[12,32,60,90,123,160]
        if mode.startswith('web'): checks=[20,49,70,92,123,160]
        while proc.poll() is None and time.monotonic()<until:
            if checks and time.monotonic()-start>=checks[0]:
                at=checks.pop(0)
                ss.write(('\n# '+stamp()+'\n').encode()); ss.flush()
                sp.run(['ss','-lntp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],stdout=ss,stderr=ss)
                for g,h in ports.items():
                    if proc.poll() is not None:break
                    scheme='http' if g==80 else 'https'
                    c=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','5','-i','-v','--no-progress-meter','-H','Host: 192.168.0.1','-H','Connection: close']
                    if g==443:c.append('-k')
                    c.append(f'{scheme}://127.0.0.1:{h}/')
                    probes.write(('\n# '+stamp()+' '+shlex.join(c)+'\n').encode()); probes.flush()
                    if mode.startswith('web'):
                        # Keep curl output byte-for-byte, including headers, separate from diagnostics.
                        with (D/f'{at}s-{scheme}.raw').open('wb') as raw:
                            r=sp.run(c,stdout=raw,stderr=probes)
                        probes.write((D/f'{at}s-{scheme}.raw').read_bytes())
                    else:
                        r=sp.run(c,stdout=probes,stderr=sp.STDOUT)
                    probes.write(('\n# curl exit '+str(r.returncode)+'\n').encode());probes.flush()
            time.sleep(.25)
    finally:
        if proc.poll() is None:
            print(stamp(),'stopping own guest (time limit or signal)',file=log)
            proc.terminate()
            try:proc.wait(timeout=6)
            except sp.TimeoutExpired:proc.kill();proc.wait()
        print(stamp(),'QEMU returncode',proc.returncode,file=log)
        if (D/'observe.log').exists():
            raw=(D/'observe.log').read_bytes()
            (D/'netstat.txt').write_bytes(b''.join(re.findall(rb'===== BEGIN [^\n]+\n== NET ==.*?== END NET ==\r*\n',raw,re.S)))
        if (D/'console.log').exists():
            print('Finished',name,'QEMU',proc.returncode,'console bytes',(D/'console.log').stat().st_size)
