#!/usr/bin/env python3
"""One instance, user-mode isolated networking, guest observations via virtio console."""
from pathlib import Path
import time, os, subprocess, socket, signal, shlex, sys, json
w = Path(os.environ["W"])
dest = Path(os.environ["O"])/sys.argv[1]
dest.mkdir(exist_ok=True)
os.chdir(dest)
def interrupt(sig, frame):
    raise KeyboardInterrupt
signal.signal(signal.SIGTERM, interrupt)
signal.signal(signal.SIGHUP, interrupt)
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port = s.getsockname()[1]
opts = 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 ramdisk_size=131072 panic=1 initcall_blacklist=device_init_module,pcmex_init_module init=/lab-init'
args = ['qemu-system-aarch64','-name','B09-29-'+sys.argv[1],'-machine','virt,highmem=off,gic-version=2','-cpu','cortex-a72','-accel','tcg','-smp','2','-m','1024M','-nodefaults','-display','none','-no-reboot','-monitor','none',
        '-serial','file:console.log','-chardev','file,id=obs,path=observations.log','-device','virtio-serial-device','-device','virtconsole,chardev=obs',
        '-kernel',str(w/'image/smg500_kernel'),'-initrd',str(w/'observed.gz'),'-append',opts,
        '-drive',f'file={w}/emmc.raw,format=raw,if=none,id=emmc,snapshot=on','-device','virtio-blk-device,drive=emmc',
        '-netdev',f'user,id=lan,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:{port}-192.168.1.2:80','-device','virtio-net-device,netdev=lan,mac=52:54:00:09:29:01','-object',f'filter-dump,id=localdiag,netdev=lan,maxlen=54,file={w}/nic-headers.pcap']
Path('qemu.cmd').write_text(shlex.join(args)+'\n')
Path('host_port').write_text(str(port)+'\n')
start = time.monotonic()
def elapsed(): return round(time.monotonic()-start,2)
def mark(*a): print(time.strftime('%FT%TZ',time.gmtime()),elapsed(),*a,flush=True)
def collect_ss():
    r = subprocess.run(['ss','-lntp',f'sport = :{port}'],capture_output=True)
    with open('ss-host.txt','ab') as h: h.write(r.stdout+r.stderr)
    return (f'pid={vm.pid},'.encode() in r.stdout and f'127.0.0.1:{port}'.encode() in r.stdout)
def curl(i):
    if not collect_ss() or vm.poll() is not None:
        mark('No matching loopback listener owned by this VM')
        return
    args=['curl','-q','--noproxy','*','--http1.1','--raw','--verbose','--max-time','6','--connect-timeout','3','-i','-H','Host: 192.168.1.2','-H','Connection: close',f'http://127.0.0.1:{port}/']
    mark(shlex.join(args))
    res = subprocess.run(args,capture_output=True)
    Path(f'curl-{i}.log').write_bytes(res.stderr)
    Path(f'curl-{i}.http').write_bytes(res.stdout)
    Path(f'curl-{i}.exit').write_text(str(res.returncode)+'\n')
    mark('curl',i,'exit',res.returncode,'bytes',len(res.stdout),res.stdout[:100])
with open('qemu.log','wb') as log:
    vm = subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
    try:
        mark('starting',vm.pid,'host_port',port)
        for i,target in enumerate([36,59,68,90],1):
            try:
                vm.wait(timeout=max(0,target-elapsed()))
                break
            except subprocess.TimeoutExpired:
                curl(i)
        if vm.poll() is None:
            try: vm.wait(timeout=5)
            except subprocess.TimeoutExpired: pass
    finally:
        if vm.poll() is None:
            mark('SIGTERM',vm.pid)
            vm.terminate()
            try: vm.wait(timeout=6)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        mark('reaped',vm.pid,vm.returncode)
        Path('qemu.exit').write_text(str(vm.returncode)+'\n')
        collect_ss()

