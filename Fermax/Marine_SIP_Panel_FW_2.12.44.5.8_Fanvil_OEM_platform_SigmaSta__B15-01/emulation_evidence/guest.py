"""One QEMU child per invocation, RAM only. Serial-only diagnostics, local forwards."""
import sys, os, subprocess as sp, socket, shlex, time, json, signal
from pathlib import Path
from http_capture import OUT,capture,PAGES
mode=sys.argv[1]
assert mode in ('stock','normal','maintenance','noaudio','managed')
base=OUT.parent
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
dest=OUT/mode
dest.mkdir(exist_ok=True)
log=dest/'console.log'
ip='192.168.1.179'
def allocate():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={80:allocate(),443:allocate(),8080:allocate()}
assert len(set(ports.values()))==len(ports)
net='user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,'+','.join(
    f'hostfwd=tcp:127.0.0.1:{h}-{ip}:{g}' for g,h in ports.items())
if mode!='stock': net+=',dhcpstart=192.168.1.179'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','512',
     '-no-reboot','-display','none','-monitor','none','-serial','stdio',
     '-kernel',str(kernel),'-initrd',str(base/'_work'/(mode+'.cpio')),
     '-append','console=ttyAMA0,115200 rdinit=/init panic=1',
     '-netdev',net,'-device','virtio-net-device,netdev=n0','-device','virtio-rng-device']
(dest/'argv.txt').write_text(shlex.join(cmd)+'\n')
(dest/'forwards.json').write_text(json.dumps(ports,indent=2)+'\n')
def interrupted(*_): raise InterruptedError()
signal.signal(signal.SIGHUP,interrupted)
signal.signal(signal.SIGTERM,interrupted)
def wait_for(marker,seconds,start=0):
    until=time.monotonic()+seconds
    while time.monotonic()<until and proc.poll() is None:
        if marker in log.read_bytes()[start:]: return True
        time.sleep(.25)
    return False
def send(s):
    proc.stdin.write((s+'\n').encode())
    proc.stdin.flush()
def between(data,a,b,path):
    if a in data and b in data.split(a,1)[1]:
        path.write_bytes(data.split(a,1)[1].split(b,1)[0].lstrip(b'\r\n'))
with log.open('wb') as stream,(dest/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.PIPE,stdout=stream,stderr=err)
    print('vm pid',proc.pid,'mode',mode,'ports',ports,flush=True)
    try:
        ready=wait_for(b'rc init done',40)
        print('rcS completed:',ready,flush=True)
        if proc.poll() is None:
            time.sleep(22 if mode in ('noaudio','managed') else 8)
            if mode=='managed':
                send('echo IP_BEFORE; ifconfig br0; ifconfig br0 192.168.1.179 netmask 255.255.255.0 up; echo IP_AFTER; ifconfig br0')
                time.sleep(1)
            start=log.stat().st_size
            send('/lab/report')
            reported=wait_for(b'=== report complete ===',12,start)
            print('report read:',reported,flush=True)
            data=log.read_bytes()[start:]
            between(data,b'=== netstat begin ===',b'=== netstat end ===',dest/'netstat.txt')
            between(data,b'=== processes ===',b'=== netstat begin ===',dest/'ps.txt')
            between(data,b'=== dmesg begin ===',b'=== dmesg end ===',dest/'kernel.log')
            with (dest/'host_ss.txt').open('wb') as f:
                for p in ports.values():
                    sp.run(['ss','-lntp','sport','=',':'+str(p)],stdout=f,stderr=f)
            if reported:
                for port in [80,8080]:
                    if (':%d '%port).encode() in (dest/'netstat.txt').read_bytes():
                        capture(ports[port],mode+'/'+str(port)+'_',pages=([('root','/')] if mode in ('noaudio','managed') else PAGES),host=ip+(':'+str(port) if port!=80 else ''))
                if mode=='managed':
                    # The stock app supervisor sleeps 90s before its first check.
                    sp.run([sys.executable,str(OUT/'ui_assets.py')],check=False)
                    time.sleep(80)
                    send('echo WATCHDOG_CHECK; cat /proc/uptime; ifconfig br0; ps; netstat -lntup')
                    time.sleep(2)
                    capture(ports[80],mode+'/repeat_',pages=[('root','/')],host=ip)
                else:
                    time.sleep(5)
                start=log.stat().st_size
                send('echo BEGIN_AGAIN; cat /proc/uptime; ps; netstat -lntup; echo END_AGAIN')
                time.sleep(2)
                (dest/'later.txt').write_bytes(log.read_bytes()[start:])
                send('poweroff -f')
                try: proc.wait(timeout=5)
                except sp.TimeoutExpired: pass
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except sp.TimeoutExpired: proc.kill(); proc.wait()
        print('QEMU exit',proc.returncode,flush=True)
