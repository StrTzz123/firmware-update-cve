"""Export QEMU's own virt device tree and add one 480x272 RGB565 memory framebuffer."""
import ctypes as c,struct,os,subprocess as sp,sys
from pathlib import Path
w=Path(os.environ['W'])
lib=c.CDLL('libfdt.so.1')
def call(name,*args):
    r=getattr(lib,'fdt_'+name)(*args)
    if r<0: raise RuntimeError((name,r))
    return r
def u(*v): return struct.pack('>'+'I'*len(v),*v)
def setprop(node,name,val):
    call('setprop',buf,node,name,val,len(val))
def node(parent,name,props):
    n=call('add_subnode',buf,parent,name)
    for k,v in props.items(): setprop(n,k.encode(),v)
    return n
dst=w/'virt.dtb'
sp.run(['/usr/bin/qemu-system-arm','-machine','virt,highmem=off,dumpdtb='+str(dst),'-accel','tcg','-cpu','cortex-a15','-m','768','-smp','1','-display','none','-serial','none','-monitor','none','-nic','none','-device','virtio-net-device'],check=True)
blob=dst.read_bytes()
buf=c.create_string_buffer(len(blob)+4096)
call('open_into',blob,buf,len(buf))
reg=u(0,0x60000000,0,0x100000)
reserved=lib.fdt_path_offset(buf,b'/reserved-memory')
cells={'#address-cells':u(2),'#size-cells':u(2)}
if reserved==-1: reserved=node(0,b'reserved-memory',{**cells,'ranges':b''})
node(reserved,b'framebuffer@60000000',{'reg':reg,'no-map':b''})
chosen=call('path_offset',buf,b'/chosen')
if 'display' in sys.argv: setprop(chosen,b'ranges',b'')
for k,v in cells.items(): setprop(chosen,k.encode(),v)
node(chosen,b'framebuffer@60000000',{'compatible':b'simple-framebuffer\0','reg':reg,'width':u(480),'height':u(272),'stride':u(960),'format':b'r5g6b5\0','status':b'okay\0'})
call('pack',buf)
(w/'virt-fb.dtb').write_bytes(buf.raw[:struct.unpack_from('>I',buf.raw,4)[0]])
