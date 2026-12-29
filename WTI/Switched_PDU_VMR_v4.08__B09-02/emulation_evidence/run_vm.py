"""One bounded ARM VM. Only the guest HTTP listener is forwarded, to host loopback."""
import os, sys, socket, time, signal, subprocess as sp, pathlib, shlex, json, re
P=pathlib.Path
W=P(os.environ['W'])
K=P(os.environ['KDIR'])/'vmlinuz-6.1.0-50-armmp'
D=P(os.environ['OUT'])/sys.argv[1]
D.mkdir(exist_ok=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
ip='192.168.76.10'
url=f'http://127.0.0.1:{port}/'
args=['qemu-system-arm','-name','B09-02-compat','-M','virt,highmem=off','-cpu','cortex-a15',
      '-smp','2','-m','768M','-accel','tcg','-nodefaults','-display','none','-monitor','none',
      '-no-reboot','-kernel',str(K),'-initrd',str(W/'virt.cpio'),
      '-append','console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit=/lab/init loglevel=7 panic=2 net.ifnames=0',
      '-serial','file:'+str(D/'console.log'),'-device','virtio-rng-device',
      '-netdev',f'user,id=lan,restrict=on,net=192.168.76.0/24,host=192.168.76.2,dhcpstart={ip},hostfwd=tcp:127.0.0.1:{port}-{ip}:80',
      '-device','virtio-net-device,netdev=lan,mac=52:54:00:09:02:01','-pidfile',str(W/'b09.pid')]
if sys.argv[1] in ('attempt2','attempt3'):
    args.extend(['-netdev','hubport,id=aux,hubid=7','-device','virtio-net-device,netdev=aux,mac=52:54:00:09:02:02'])
meta={'start':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'url':url,'host_port':port,'guest':ip+':80','probes':[]}
(D/'qemu.command').write_text(shlex.join(args)+'\n')
def stop(signum, frame): raise SystemExit(128+signum)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
def readconsole():
    p=D/'console.log'
    return p.read_bytes() if p.exists() else b''
def capture(stage):
    ss=sp.run(['ss','-lntp',f'sport = :{port}'],stdout=sp.PIPE,stderr=sp.STDOUT).stdout
    (D/f'ss-{stage}.txt').write_bytes(ss)
    if f'pid={vm.pid},'.encode() not in ss or vm.poll()!=None:
        raise RuntimeError('No matching QEMU loopback forward')
    curl=['/usr/bin/curl','-q','--noproxy','*','-sS','-i','-v','--http1.1','--max-time','4','--connect-timeout','2','-H','Host: '+ip,'-H','Connection: close',url]
    (D/f'curl-{stage}.command').write_text(shlex.join(curl)+'\n')
    r=sp.run(curl,stdout=sp.PIPE,stderr=sp.PIPE,timeout=7)
    (D/f'curl-{stage}.raw').write_bytes(r.stdout)
    (D/f'curl-{stage}.stderr').write_bytes(r.stderr)
    record={'stage':stage,'exit':r.returncode,'bytes':len(r.stdout),'status':r.stdout.partition(b'\r\n')[0][:150].decode('latin1')}
    meta['probes'].append(record)
    print(record,flush=True)
start=time.monotonic()
with (D/'qemu.stderr').open('wb') as err:
    vm=sp.Popen(args,cwd=W,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    meta['pid']=vm.pid
    print('started',vm.pid,url,flush=True)
    try:
        phases=['sysv','webs','server','final']
        meta['end_reason']='timeout'
        while time.monotonic()-start<110:
            log=readconsole()
            if vm.poll() is not None:
                meta['end_reason']='qemu exited'
                break
            if b'Kernel panic' in log:
                meta['end_reason']='guest panic'
                break
            for stage in phases.copy():
                if ('===ENDSTATE '+stage+'===').encode() in log:
                    phases.remove(stage)
                    capture(stage)
            if b'===DONE===' in log:
                meta['end_reason']='observations complete'
                break
            time.sleep(.3)
    finally:
        for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,signal.SIG_IGN)
        if vm.poll() is None: vm.terminate()
        try: vm.wait(timeout=5)
        except sp.TimeoutExpired:
            vm.kill()
            vm.wait()
        meta.update(elapsed=round(time.monotonic()-start,2),qemu_return=vm.returncode,stop=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
        (D/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
        log=readconsole()
        (D/'netstat.txt').write_bytes(b''.join(re.findall(rb'===NET [^=]+===.*?===ENDNET [^=]+===\r?\n',log,re.S)))
        with (D/'probes.txt').open('wb') as f:
            for record in meta['probes']:
                prefix=D/('curl-'+record['stage'])
                for ext in ('.command','.stderr','.raw'):
                    f.write(('\n--- '+prefix.name+ext+' ---\n').encode())
                    f.write(prefix.with_suffix(ext).read_bytes())
        print('stopped',meta,flush=True)
