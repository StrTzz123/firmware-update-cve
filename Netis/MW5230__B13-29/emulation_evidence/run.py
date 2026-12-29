#!/usr/bin/env python3
"""Run a single guest, save raw serial/HTTP output and always reap our child."""
import os, time, subprocess as sp, sys, socket, json, shlex, signal, re
from pathlib import Path
from datetime import datetime
out=Path(__file__).resolve().parent
work=Path(os.environ.get('B13_ROOT',out.parent))/'_work'
mode=sys.argv[1]
subnet='192.168.1' if mode=='bridged' else '192.168.0'
guest_ip=subnet+'.1'
log=out/mode
log.mkdir(exist_ok=True)
def stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")
def capture(name,*cmd):
    r=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT)
    (log/name).write_bytes(r.stdout)
    return r
def on_signal(*args):
    raise InterruptedError
for sig in (signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,on_signal)
if capture("qemu.before.txt","pgrep","-a","qemu-system").returncode!=1:
    raise SystemExit("Refusing to start another VM")
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
cmd=['qemu-system-mips','-M','malta','-cpu','24Kf','-m','256','-nodefaults','-display','none',
     '-monitor','none','-serial','stdio','-no-reboot','-kernel',str(kernel),
     '-initrd',str(work/(mode+'.cpio.gz')),'-append','console=ttyS0,115200 rdinit=/init panic=2',
     '-netdev',f'user,id=lan,restrict=on,ipv6=off,net={subnet}.0/24,host={subnet}.2,hostfwd=tcp:127.0.0.1:{port}-{guest_ip}:80',
     '-device','pcnet,netdev=lan']
(log/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
summary=dict(mode=mode,host_port=port,guest=guest_ip+':80',started=stamp(),probes=[])
def fetch(label,path):
    curl=['curl','-q','--noproxy','*','-sS','--include','--raw','--http1.1','--connect-timeout','2','--max-time','4',
        '-H',f'Host: {guest_ip}','-H','Connection: close',f'http://127.0.0.1:{port}'+path]
    (log/(label+'.cmd')).write_text(shlex.join(curl)+'\n')
    r=sp.run(curl,stdout=sp.PIPE,stderr=sp.PIPE)
    (log/(label+'.http')).write_bytes(r.stdout)
    (log/(label+'.stderr')).write_bytes(r.stderr)
    status=r.stdout.partition(b'\r\n')[0][:90].decode('latin1')
    summary['probes'].append(dict(time=stamp(),path=path,file=label+'.http',exit=r.returncode,status=status,bytes=len(r.stdout),error=r.stderr.decode(errors='replace')))
    return status
def host_ss():
    r=sp.run(['ss','-lntp',f'sport = :{port}'],stdout=sp.PIPE,stderr=sp.STDOUT)
    (log/'ss.txt').write_bytes(r.stdout)
console=log/'console.log'
with console.open('wb') as f, (log/'qemu.stderr.log').open('wb') as err:
    vm=sp.Popen(cmd,stdin=sp.PIPE,stdout=f,stderr=err,cwd=work)
    try:
        summary['pid']=vm.pid
        t0=time.monotonic()
        done=set()
        while vm.poll() is None and time.monotonic()-t0<(110 if mode=="bridged" else 65):
            buf=console.read_bytes()
            if b'Please press Enter' in buf and 'key' not in done:
                vm.stdin.write(b'\r')
                vm.stdin.flush()
                done.add('key')
                summary['enter']=stamp()
            if b'=== B13 ready end ===' in buf and 'ready' not in done:
                done.add('ready')
                host_ss()
                status=fetch('root','/')
                if status.startswith('HTTP/'):
                    fetch('index','/index.htm')
                    fetch('update','/update.htm')
            if b'=== B13 done ===' in buf:
                fetch('repeat','/')
                time.sleep(0.5)
                break
            if mode == 'factory' and b'Sending SIGKILL to all processes' in buf:
                time.sleep(3)
                summary['stopped']='guest shutdown'
                break
            if len(buf)>5*1024*1024:
                summary['stopped']='serial size limit'
                break
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        vm.stdin.close()
        summary.update(finished=stamp(),qemu_exit=vm.returncode)
        capture("qemu.after.txt","pgrep","-a","qemu-system")
        (log/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(json.dumps(summary))
        data=console.read_bytes()
        with (log/'netstat.txt').open('wb') as nf:
            for m in re.finditer(rb'=== B13 (\w+) netstat ===.*?=== B13 \1 end ===\r?\n',data,re.S):
                nf.write(m.group())
