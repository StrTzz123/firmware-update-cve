"""Keep every byte of the decompressed BIX payload, add only an ELF32 BE load header."""
import sys, os, struct, shlex, subprocess as sp, time, datetime, signal
from pathlib import Path
w=Path(os.environ["W"])
direct="--direct" in sys.argv
out=Path(os.environ["OUT"])/("original-direct" if direct else "original")
out.mkdir(exist_ok=True)
assert not any(str(w)+'/' in l for l in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines())
bix=next((w/'zip').glob('SZX*/SZX*.bix')).read_bytes()
base,entry=struct.unpack_from('>II',bix,16)
b=(w/'kernel.bin').read_bytes()
assert base==0x80000000 and entry==0x80332d60
hdr=struct.pack(">16sHHIIIIIHHHHHH",b"\x7fELF\x01\x02\x01",2,8,1,entry,52,0,0x70001000,52,32,1,0,0,0)
ph=struct.pack(">IIIIIIII",1,4096,base,base,len(b),len(b),7,4096)
elf=w/"bix-kernel.elf"
elf.write_bytes((hdr+ph).ljust(4096,b'\0')+b)
assert elf.read_bytes()[4096:]==b
with (out/'header.txt').open('wb') as f:
 sp.run(['readelf','-h','-l',str(elf)],stdout=f,stderr=sp.STDOUT,check=True)
 sp.run(['qemu-system-mips','-machine','help'],stdout=f,stderr=sp.STDOUT)
cmd=['qemu-system-mips','-M','malta','-cpu','24Kc','-m','256','-display','none','-monitor','none','-serial','stdio','-kernel',str(elf),'-append','console=ttyS0,115200 earlyprintk','-nic','none','-no-reboot','-pidfile',str(w/'original.pid')]
if direct:
 # Direct boot with generic loader: no Malta kernel PROM parameters injected.
 cmd[cmd.index('-kernel'):cmd.index('-nic')]=['-device',f'loader,file={w/"kernel.bin"},addr=0,force-raw=on','-device',f'loader,addr={entry | 0xffffffff00000000:#x},cpu-num=0']
def stop(sig,frame):raise SystemExit(sig+128)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,stop)
with (out/'run.txt').open('w') as f,(out/'console.log').open('wb') as serial,(out/'qemu.stderr').open('wb') as err:
 print(datetime.datetime.now().astimezone().isoformat(),shlex.join(cmd),file=f,flush=True)
 p=sp.Popen(cmd,cwd=w,stdin=sp.DEVNULL,stdout=serial,stderr=err)
 try:
  print('pid',p.pid,file=f,flush=True)
  p.wait(timeout=18)
 except sp.TimeoutExpired:
  print('18 s observation timeout',file=f)
 finally:
  if p.poll() is None:
   p.terminate()
   try:p.wait(timeout=5)
   except sp.TimeoutExpired:p.kill();p.wait()
  print(datetime.datetime.now().astimezone().isoformat(),'exit',p.returncode,'serial bytes',serial.tell(),file=f)
