#!/usr/bin/env python3
"""One transient ARM guest, no disk, no routed network, local GET / only."""
import os, pathlib, shlex, signal, socket, subprocess as sp, sys, time, datetime, re
home = pathlib.Path.home()
root = pathlib.Path.cwd()
assert root == home / 'lab_runs/B08-18'
dst = pathlib.Path(os.environ.get("DEST",root/"out")).resolve()
assert dst.is_relative_to(root/'out')
work = root / '_work'
kernel = home / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
cmd = ['qemu-system-arm', '-M', 'virt,highmem=off', '-cpu', 'max',
       '-m', '768M', '-smp', '2', '-accel', 'tcg', '-nodefaults', '-display', 'none',
       '-serial', 'stdio', '-no-reboot', '-monitor', 'none',
       '-pidfile', str(work/'qemu.pid'), '-kernel', str(kernel), '-initrd', str(work/'boot.cpio.gz'),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab/init loglevel=7 panic=-1 net.ifnames=0',
       '-netdev', 'user,id=n,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dns=192.168.0.3,dhcpstart=192.168.0.15,hostfwd=tcp:127.0.0.1:%d-192.168.0.1:80'%port,
       '-device', 'virtio-net-device,netdev=n,mac=52:54:00:08:18:01',
       '-object', 'rng-random,filename=/dev/urandom,id=r0','-device','virtio-rng-device,rng=r0']
dual = 'LAB_DUAL' in (work/'rootfs/lab/init').read_text()
if dual:
    with socket.socket() as second:
        second.bind(('127.0.0.1',0))
        tlsport = second.getsockname()[1]
        if port == tlsport:
            raise RuntimeError('ephemeral port collision')
    cmd[cmd.index('-netdev')+1] += ',hostfwd=tcp:127.0.0.1:%d-192.168.0.1:443'%tlsport
console = dst / 'console.log'
def stop(*args):
    raise SystemExit("VM controller interrupted")
for s in [signal.SIGHUP,signal.SIGINT,signal.SIGTERM]:
    signal.signal(s, stop)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
with (dst/'vm.log').open('w', buffering=1) as log, console.open('wb') as serial, (dst/'qemu.stderr').open('wb') as err:
    print(now(),shlex.join(cmd),file=log)
    vm = sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    try:
        print('pid',vm.pid,'port',port,file=log)
        deadline = time.monotonic() + 210
        probed = False
        while vm.poll() is None and time.monotonic() < deadline:
            data = console.read_bytes()
            if not probed and b'LAB_PROBE_NOW' in data:
                probed = True
                print(now(),'guest probe window',file=log)
                with (dst/'ss-host.txt').open('wb') as f:
                    sp.run(['ss','-ltnp','sport = :%d'%port],stdout=f,stderr=sp.STDOUT)
                if ('pid=%d,'%vm.pid) not in (dst/'ss-host.txt').read_text():
                    raise RuntimeError('Could not verify forward owner')
                curl = ['curl','-q','--noproxy','*','--http1.1','-i','--raw','-sS','--connect-timeout','3','--max-time','8','-H','Host: 192.168.0.1','-H','Connection: close','http://127.0.0.1:%d/'%port]
                print(shlex.join(curl), file=log)
                with (dst/'probes.txt').open('wb') as f, (dst/'http.raw').open('wb') as raw:
                    p=sp.run(curl,stdout=sp.PIPE,stderr=sp.PIPE)
                    raw.write(p.stdout)
                    f.write(p.stdout+p.stderr)
                    print(now(),'curl exit',p.returncode,'response bytes',len(p.stdout), file=log)
                if dual:
                    with (dst/'ss-host.txt').open('ab') as f:
                        sp.run(['ss','-ltnp','sport = :%d'%tlsport],stdout=f,stderr=sp.STDOUT)
                    if not any(('pid=%d,'%vm.pid) in line and (':%d '%tlsport) in line for line in (dst/'ss-host.txt').read_text().splitlines()):
                        raise RuntimeError('HTTPS listener not owned by this guest')
                    tls = curl[:-1] + ['--insecure', 'https://127.0.0.1:%d/'%tlsport]
                    print(shlex.join(tls),file=log)
                    p=sp.run(tls,stdout=sp.PIPE,stderr=sp.PIPE)
                    (dst/'https.raw').write_bytes(p.stdout)
                    (dst/'https-probes.txt').write_bytes(p.stdout+p.stderr)
                    print(now(),'HTTPS curl exit',p.returncode,'response bytes',len(p.stdout),file=log)
            time.sleep(.3)
        if vm.poll() is None:
            print(now(),'timeout',file=log)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except sp.TimeoutExpired:
                vm.kill()
        print(now(),'QEMU exit',vm.wait(),file=log)
        data=console.read_bytes()
        (dst/'netstat.txt').write_bytes(b''.join(re.findall(rb'(?ms)^NETSTAT_BEGIN .*?^NETSTAT_END [^\n]*\n',data)))
        if dual:
            import base64,hashlib
            match = re.search(rb'([0-9a-f]{64})  /run/loopback.raw\s*LOOPBACK_BEGIN\s*(.*?)\s*LOOPBACK_END',data,re.S)
            if match:
                raw=base64.b64decode(match[2])
                if hashlib.sha256(raw).hexdigest().encode() == match[1]:
                    (dst/'loopback-http.raw').write_bytes(raw)
                    print('guest loopback response verified, bytes',len(raw),file=log)
        print('probed',probed,'guest complete',b'LAB_FINISHED' in data,file=log)
