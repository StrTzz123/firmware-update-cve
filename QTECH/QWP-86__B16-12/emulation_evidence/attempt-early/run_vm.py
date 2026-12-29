#!/usr/bin/env python3
from pathlib import Path
import subprocess as sp, time, sys, os, signal, socket, datetime, shlex, json, re
o = Path(__file__).resolve().parent
w = o.parent / '_work'
os.chdir(w)
os.environ['HOME']=str(w/'home')
os.environ['LC_ALL']='C'
tag=sys.argv[1]
dest=o if tag=='virt' else o/tag
dest.mkdir(exist_ok=True)
def log(*args):
    print(datetime.datetime.now().astimezone().isoformat(timespec="seconds"),*args, flush=True)
def select_ports():
    with socket.socket() as a, socket.socket() as b:
        a.bind(('127.0.0.1',0))
        b.bind(('127.0.0.1',0))
        return {80:a.getsockname()[1],443:b.getsockname()[1]}
ports=select_ports()
guest='10.0.2.15'
net='user,id=lab,restrict=on,ipv6=off' + ''.join(f',hostfwd=tcp:127.0.0.1:{h}-{guest}:{p}' for p,h in ports.items())
args=['qemu-system-aarch64','-machine','virt','-cpu','cortex-a53','-smp','2','-m','768','-accel','tcg',
      '-no-user-config','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio',
      '-pidfile',str(w/'virt.pid'),'-kernel',str(w/'Image.virt'),'-initrd',str(w/(tag+sys.argv[2])),
      '-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1',
      '-netdev',net, '-device','virtio-net-device,netdev=lab,mac=52:54:00:16:12:01']
log(shlex.join(args))
console=dest/'console.log'
(dest/'ports.json').write_text(json.dumps(dict(host='127.0.0.1',guest=guest,guest_to_host=ports),indent=2)+'\n')
def extract(buf, field, filename):
    # Retain the bytes between the last completed pair of serial markers.
    parts=re.findall(rb'==B16 '+field+rb'==\r*\n(.*?)==B16 END'+field+rb'==',buf,flags=re.S)
    if parts: (dest/filename).write_bytes(parts[-1])
def snapshots(buf):
    for k,n in [('NET','netstat.txt'),('ADDR','addr.txt'),('PROC','ps.txt'),('BOARD','board.txt'),
                ('DMESG','dmesg.log'),('LOGREAD','logread.log')]:
        extract(buf,k.encode(),n)
def check_ports():
    cmd=['ss','-ltnp',f'( sport = :{ports[80]} or sport = :{ports[443]} )']
    rec=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT)
    (dest/'host-ss.txt').write_bytes(rec.stdout)
    log(shlex.join(cmd),rec.returncode)
def probe(label,proto,path):
    why=proto=='https'
    url=f"{proto}://127.0.0.1:{ports[443 if why else 80]}{path}"
    cmd=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','14',
         '-sS','-i','--raw','-H','Host: '+guest,'-H','Connection: close']
    if why: cmd+=['-k']
    cmd+=[url]
    log(shlex.join(cmd))
    res=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
    (dest/(label+'.http')).write_bytes(res.stdout)
    (dest/(label+'.stderr')).write_bytes(res.stderr)
    with (dest/'probes.txt').open('ab') as f:
        f.write(('\n$ '+shlex.join(cmd)+'\n').encode()+res.stdout+res.stderr+f'\n[curl exit={res.returncode}]\n'.encode())
    log(label,res.returncode,len(res.stdout),res.stdout[:70].splitlines()[:1],res.stderr[:120])
    return res.stdout
def do_probes(pre):
    check_ports()
    page=probe(pre+'root','http','/')
    if b'cgi-bin/luci/' in page: probe(pre+'luci','http','/cgi-bin/luci/')
    if page.startswith(b'HTTP/'): probe(pre+'tls-root','https','/')
    return page.startswith(b'HTTP/')
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM):
    signal.signal(sig,stop)
start=time.monotonic()
(dest/'probes.txt').write_bytes(b'')
with console.open('wb') as so,(dest/'qemu.stderr.log').open('wb') as se:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=so,stderr=se,start_new_session=True)
    try:
        log('pid',vm.pid)
        success=False
        attempts=0
        while vm.poll() is None:
            time.sleep(2)
            elapsed=time.monotonic()-start
            buf=console.read_bytes()
            snapshots(buf)
            if elapsed>=30 and b'==B16 SNAP' not in buf and elapsed>=65:
                log('no observer marker, stopping at',round(elapsed))
                break
            if elapsed>=39 and b'==B16 ENDNET==' in buf and not success and attempts<2 and elapsed>=(39+attempts*43):
                success=do_probes('early-' if not attempts else 'retry-')
                attempts+=1
            if elapsed>45 and not success and b'==B16 ENDADDR==' in buf and guest.encode() not in buf and b'==B16 ENDLOGREAD==' in buf:
                log('no guest address in diagnostics')
                break
            if (b'==B16 RC_END==' in buf and b'==B16 ENDSNAP==' in buf and buf.count(b'==B16 ENDSNAP==')>=5) or elapsed>=218:
                log('RC_END',b'==B16 RC_END==' in buf,'snapshots',buf.count(b'==B16 ENDSNAP=='))
                success=do_probes('')
                break
        log('HTTP response obtained',success)
    finally:
        for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM): signal.signal(sig,signal.SIG_IGN)
        if vm.poll() is None:
            log('terminating own QEMU',vm.pid)
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        log('QEMU exit',vm.returncode,'elapsed',round(time.monotonic()-start,2))
        snapshots(console.read_bytes())
