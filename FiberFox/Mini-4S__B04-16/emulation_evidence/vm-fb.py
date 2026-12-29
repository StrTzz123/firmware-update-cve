#!/usr/bin/env python3
"""One QEMU ARM system. Only contact its own loopback forward. Save unfiltered UART bytes."""
import os,sys,subprocess as sp, time,shlex,socket,signal,selectors,datetime,json
from pathlib import Path
W=Path(os.environ['W'])
D=Path(os.environ['OUT'])
K=Path(os.environ['KDIR'])/'vmlinuz-6.1.0-50-armmp'
def log(s):
    with (D/'events.log').open('a') as f:
        print(datetime.datetime.now().astimezone().isoformat(),s,file=f)
def interrupted(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(sig,interrupted)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
argv=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-m','512','-nodefaults','-display','none','-no-reboot','-monitor','none','-serial','stdio','-dtb',str(W/'virt-fb.dtb'),'-kernel',str(K),'-initrd',str(W/'guest.cpio'),'-append','console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=-1','-netdev',f'user,id=lan,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80','-device','virtio-net-device,netdev=lan']
(D/'qemu.argv').write_text(shlex.join(argv)+'\n')
(D/'events.log').write_bytes(b'')
raw=bytearray()
sel=selectors.DefaultSelector()
def until(marker,seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if marker and marker in raw: return True
        if sel.select(0.15):
            data=os.read(vm.stdout.fileno(),65536)
            if not data: break
            console.write(data)
            raw.extend(data)
            if len(raw)>12000000: raise RuntimeError('UART size limit')
        elif vm.poll() is not None: break
    return False
def send(line):
    log('UART input '+repr(line))
    vm.stdin.write((line+'\n').encode())
    vm.stdin.flush()
def block(start,stop,name):
    i=raw.index(start)+len(start)
    j=raw.index(stop,i)
    (D/name).write_bytes(raw[i:j])
with (D/'console.log').open('wb',buffering=0) as console,(D/'qemu.stderr').open('wb') as err:
    vm=sp.Popen(argv,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err)
    try:
        sel.register(vm.stdout, selectors.EVENT_READ)
        log(f'pid={vm.pid} port={port}')
        if not until(b'activate this console',38):
            log('askfirst prompt not observed within budget')
        send('')
        until(None,0.8)
        send('sh /lab/check.sh')
        if not until(b'__B04_READY__',25): raise RuntimeError('no guest snapshot marker')
        log('guest snapshot acquired')
        block(b'__B04_NETSTAT__',b'__B04_ENDNET__','netstat.txt')
        block(b'__B04_BEFORE__',b'__B04_NETWORK__','before-network.txt')
        ss=sp.check_output(['ss','-ltnp','sport','=',':'+str(port)])
        (D/'ss.txt').write_bytes(ss)
        if ('pid='+str(vm.pid)+',').encode() not in ss:
            raise RuntimeError('forward owner mismatch')
        args=['curl','-q','--noproxy','*','-sSiv','--max-time','6','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
        log(shlex.join(args))
        with (D/'probes.txt').open('wb') as out:
            rc=sp.run(args,stdout=out,stderr=sp.STDOUT,timeout=9).returncode
        log('curl exit='+str(rc))
        send('mount -t devpts -o mode=0622 none /dev/pts; [ -c /dev/rtc0 ] && [ ! -e /dev/rtc ] && ln -s rtc0 /dev/rtc; sh /lab/diagnose.sh')
        if until(b'__DIAG_END__',40):
            block(b'__DIAG_BEGIN__',b'__DIAG_END__','apps.txt')
        else: log('application check incomplete')
        send("echo __LATE''_START__; cat /proc/uptime; ps; netstat -lntu; echo __LATE''_END__")
        if until(b'__LATE_END__',6):
            block(b'__LATE_START__',b'__LATE_END__','late.txt')
        send("echo __DMESG''_START__; dmesg; echo __DMESG''_END__")
        if until(b'__DMESG_END__',8):
            block(b'__DMESG_START__',b'__DMESG_END__','dmesg.log')
        send('sync; poweroff -f')
        until(None,5)
    finally:
        try: vm.wait(timeout=0.4)
        except sp.TimeoutExpired: pass
        if vm.poll() is None:
            log('terminating QEMU')
            vm.terminate()
            try: vm.wait(timeout=4)
            except sp.TimeoutExpired: vm.kill()
        log('qemu exit='+str(vm.wait()))
        print((D/'events.log').read_text(),flush=True)
        print(bytes(raw[-1800:]).decode(errors='replace'))
