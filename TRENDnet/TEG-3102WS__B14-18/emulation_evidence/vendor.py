#!/usr/bin/env python3
"""Try the vendor kernel with the embedded initramfs on the available Malta machine."""
import os, struct, subprocess, time, shlex, signal
from pathlib import Path
w=Path(os.environ['W'])
o=Path(os.environ['O'])
image=(w/'inner/image/series_vmlinux.bix').read_bytes()
data=(w/'vmlinux.raw').read_bytes()
load,entry=struct.unpack_from('>II',image,0x10)
assert (load,entry)==(0x80000000,0x802c4be0)
header=struct.pack('>16sHHIIIIIHHHHHH',b'\x7fELF\x01\x02\x01',2,8,1,entry,52,0,0x70001001,52,32,1,0,0,0)
segment=struct.pack('>8I',1,4096,load,load,len(data),len(data),7,4096)
(w/'vendor.elf').write_bytes((header+segment).ljust(4096,b'\0')+data)
assert (w/'vendor.elf').read_bytes()[4096:]==data
tag='vendor'
cmd=['qemu-system-mips','-M','malta','-cpu','24Kf','-m','256M','-display','none','-no-reboot','-nic','none','-monitor','stdio','-serial','file:'+str(o/(tag+'-console.log')),'-kernel',str(w/'vendor.elf'),'-append','console=ttyS0,115200 rtk_dma_size=8M']
def stop(*args):
    raise SystemExit(1)
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGHUP,stop)
if os.environ.get("LOAD_MODE")=="loader":
    cmd=cmd[:cmd.index('-kernel')]
    cmd[-1]='file:'+str(o/'loader-console.log')
    cmd+=['-device','loader,file='+str(w/'vmlinux.raw')+',addr=0x0,force-raw=on','-device','loader,cpu-num=0,addr=0xffffffff802c4be0']
    tag='loader'
else:
    tag='vendor'
with (o/(tag+'-run.log')).open('w') as log, (o/(tag+'-monitor.log')).open('wb') as monitor, (o/(tag+'-stderr.log')).open('wb') as err:
    print(time.strftime('%FT%T%z'),shlex.join(cmd),file=log,flush=True)
    print(f'Payload unchanged. ELF load={load:#x} entry={entry:#x}, len={len(data)}',file=log)
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=monitor,stderr=err)
    try:
        print('PID',p.pid,file=log,flush=True)
        for i in range(3):
            time.sleep(4)
            if p.poll() is not None: break
            print(time.strftime('%FT%T%z'),'info registers',file=log,flush=True)
            p.stdin.write(b'info registers\n')
            p.stdin.flush()
        if p.poll() is None:
            time.sleep(1)
            print('End observation, monitor quit',file=log)
            p.stdin.write(b'quit\n')
            p.stdin.flush()
            p.wait(timeout=5)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        print(time.strftime('%FT%T%z'),'exit',p.returncode,'console bytes',(o/(tag+'-console.log')).stat().st_size if (o/(tag+'-console.log')).exists() else None,file=log)

