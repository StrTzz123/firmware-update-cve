"""One isolated ARM guest. Capture serial and inspect only our own forwarding socket."""
import os, time, socket, signal, subprocess as sp, sys, shlex, json, datetime as dt
from pathlib import Path
lab = Path(os.environ['LAB'])
work = lab / '_work'
out = lab / 'out' / sys.argv[1]
out.mkdir(exist_ok=True)
kernel = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()
def stop(sig, frame):
    raise SystemExit(128+sig)
for sig in [signal.SIGHUP, signal.SIGINT, signal.SIGTERM]:
    signal.signal(sig,stop)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
cmd=['qemu-system-arm','-machine','virt,highmem=off','-accel','tcg','-cpu','max','-m','512M','-smp','2',
     '-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio',
     '-kernel',str(kernel),'-initrd',str(work/'guest.cpio.gz'),
     '-append','console=ttyAMA0,115200 rdinit=/init panic=1 loglevel=7',
     '-netdev',f'user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
     '-device','virtio-net-device,netdev=n0','-device','virtio-rng-device']
if (work/'spi.dtb').is_file(): cmd.extend(['-dtb',str(work/'spi.dtb')])
console=out/'console.log'
meta=dict(start=now(),guest='10.0.2.15:80',host_port=port,cmd=cmd,window=False)
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def save():
    (out/'run.json').write_text(json.dumps(meta, indent=2)+'\n')
save()
with console.open('wb') as c, (out/'qemu.stderr').open('wb') as e:
    vm=sp.Popen(cmd,stdout=c,stderr=e,stdin=sp.DEVNULL,cwd=work)
    try:
        meta['pid']=vm.pid
        save()
        start=time.monotonic()
        while vm.poll() is None:
            if time.monotonic()-start>195:
                meta['timeout']=True
                break
            if not meta['window'] and b'=== HTTP_WINDOW ===' in console.read_bytes():
                meta['window']=True
                meta['probe_at']=now()
                with (out/'host-ss.txt').open('wb') as ss:
                    sp.run(['ss','-ltnp',f'sport = :{port}'],stdout=ss,stderr=sp.STDOUT)
                if f'pid={vm.pid},'.encode() not in (out/'host-ss.txt').read_bytes():
                    raise RuntimeError('Could not confirm forwarding socket belongs to this QEMU')
                curl=['curl','-q','--noproxy','*','-sS','-v','--http1.1','--raw','--connect-timeout','3','--max-time','8',
                      '-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                meta['curl']=curl
                with (out/'probes.txt').open('wb') as raw,(out/'curl.stderr').open('wb') as err:
                    r=sp.run(curl+['-i'],stdout=raw,stderr=err,timeout=12)
                meta['curl'].append('-i')
                meta['curl_exit']=r.returncode
                meta['response_bytes']=(out/'probes.txt').stat().st_size
                save()
                # Follow only this firmware's known landing page on the same loopback socket.
                headers=(out/'probes.txt').read_bytes().split(b'\r\n\r\n',1)[0]
                if sys.argv[1] in ('confirm','network') and b'Location: http://192.168.0.1/Login.htm' in headers.splitlines():
                    login=curl[:-1]+[f'http://127.0.0.1:{port}/Login.htm','-i']
                    if sys.argv[1]=='network': login=curl[:-2]+[f'http://127.0.0.1:{port}/Login.htm','-i']
                    with (out/'login.raw').open('wb') as raw,(out/'login.stderr').open('wb') as err:
                        page=sp.run(login,stdout=raw,stderr=err,timeout=12)
                    meta['login']=login
                    meta['login_exit']=page.returncode
                    meta['login_bytes']=(out/'login.raw').stat().st_size
                    save()
            if meta['window'] and not meta.get('recheck_at') and b'=== RECHECK ===' in console.read_bytes():
                meta['recheck_at']=now()
                with (out/'recheck.raw').open('wb') as raw,(out/'recheck.stderr').open('wb') as err:
                    r=sp.run(meta['curl'],stdout=raw,stderr=err,timeout=12)
                meta['recheck_exit']=r.returncode
                meta['recheck_bytes']=(out/'recheck.raw').stat().st_size
                save()
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=5)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta['exit']=vm.returncode
        meta['end']=now()
        save()
data=console.read_bytes()
for name,a,b in [('netstat.txt','NETSTAT','END_NETSTAT'),('netstat-early.txt','FIRST_NETSTAT','END_FIRST'),('netstat-last.txt','LAST_NETSTAT','END_LAST')]:
    import re
    match=re.search(b'=== '+a.encode()+br' ===\r?\n(.*?)=== '+b.encode()+b' ===',data,re.S)
    if match: (out/name).write_bytes(match.group(1))
print(meta)
if not meta['window']: sys.exit(1)
