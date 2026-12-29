#!/usr/bin/env python3
import os, pathlib, sys, socket, shlex, subprocess as sp, time, signal, re, json
B=pathlib.Path.cwd()
W=B/'_work'
O=pathlib.Path(sys.argv[1]).resolve()
O.relative_to(B/'out')
O.mkdir(parents=True,exist_ok=True)
kernel=pathlib.Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
os.environ['HOME']=str(W)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
def read(name):
    path=O/name
    return path.read_bytes() if path.exists() else b''
cmd=['qemu-system-arm','-name','B08-17-virt','-M','virt,highmem=off','-cpu','cortex-a15','-smp','2','-m','512M','-accel','tcg','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(W/'virt.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start loglevel=7 net.ifnames=0 panic=-1',
     '-pidfile',str(W/'vm.pid'),'-serial',f'file:{O}/console.log',
     '-netdev',f'user,id=lab,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80',
     '-device','virtio-net-device,netdev=lab,mac=52:54:00:08:17:01',
     '-object','rng-random,filename=/dev/urandom,id=rng','-device','virtio-rng-device,rng=rng',
     '-device','virtio-serial-device,id=vser','-chardev',f'file,id=diag,path={O}/guest.log','-device','virtserialport,bus=vser.0,nr=1,chardev=diag,name=lab.diag']
(O/'qemu_command.txt').write_text(shlex.join(cmd)+'\n')
vmdata={'kernel':str(kernel),'host':'127.0.0.1','host_port':port,'guest':'192.168.0.1','guest_port':80,'get':[]}
def cancel(*_):raise SystemExit(1)
for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,cancel)
def probe(index):
    curl=['curl','-q','--noproxy','*','--max-time','3','--connect-timeout','2','-sS','-v','-i','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
    with (O/f'curl{index}.log').open('wb') as f:
        rc=sp.run(curl,stdout=f,stderr=sp.STDOUT).returncode
    vmdata['get'].append({'snapshot':index,'command':shlex.join(curl),'exit':rc})
start=time.monotonic()
with (O/'qemu.log').open('wb') as log:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    vmdata['pid']=vm.pid
    try:
        done=set()
        while vm.poll() is None and time.monotonic()-start < 180:
            diag=read('guest.log') or read('console.log')
            for i in (1,2,3,4,5):
                if i not in done and f'== END SNAPSHOT {i} =='.encode() in diag:
                    done.add(i)
                    probe(i)
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            vmdata['timed_out_or_interrupted']=True
            vm.terminate()
            try:vm.wait(timeout=5)
            except sp.TimeoutExpired:vm.kill();vm.wait()
        vmdata['exit']=vm.returncode
        vmdata['elapsed']=round(time.monotonic()-start,2)
        (O/'vm.json').write_text(json.dumps(vmdata,indent=2)+'\n')
        print(json.dumps(vmdata))
diag=read('guest.log') or read('console.log')
parts=re.findall(rb'== NETSTAT [^\n]*\n.*?== END NETSTAT ==\r?\n',diag,re.S)
(O/'netstat.txt').write_bytes(b''.join(parts))
k=re.search(rb'== DMESG ==\r?\n(.*?)== END DMESG ==',diag,re.S)
if k:(O/'dmesg.log').write_bytes(k[1])
with (O/'probes.txt').open('wb') as f:
    f.write(b'=== emu_boot_probe.py / external curl (same VM) ===\n')
    f.write((B/'out/harness_curl.log').read_bytes() if (B/'out/harness_curl.log').exists() else b'no capture\n')
    for r in vmdata['get']:
        f.write(f"\n=== extended (5 = manual BusyBox control) / snapshot {r['snapshot']} / rc={r['exit']} ===\n{r['command']}\n".encode())
        f.write(read(f"curl{r['snapshot']}.log"))
