"""Add a display area in the last 4 MiB of virt RAM for Linux simplefb."""
import sys
import ctypes as c,struct,subprocess as sp
from pathlib import Path
here=Path('_work').resolve()
base=here/'virt.dtb'
# dumpdtb exits before any guest instructions run. No network for this operation.
sp.run(['qemu-system-arm','-M','virt,highmem=off,dumpdtb='+str(base),'-cpu','cortex-a15',
        '-m','768','-accel','tcg','-display','none','-monitor','none','-nodefaults','-nic','none'],check=True,timeout=12)
lib=c.CDLL('libfdt.so.1')
def use(func,*args):
    n=getattr(lib,'fdt_'+func)(*args)
    if n<0: raise RuntimeError(func,n)
    return n
buf=c.create_string_buffer(2**21)
use('open_into',base.read_bytes(),buf,len(buf))
def node(parent,name,**attrs):
    off=use('add_subnode',buf,use('path_offset',buf,parent.encode()),name.encode())
    for prop,value in attrs.items():
        if isinstance(value,int): value=struct.pack('>I',value)
        if isinstance(value,str): value=value.encode()+b'\x00'
        use('setprop',buf,off,prop.encode(),value,len(value))
reg=struct.pack('>QQ',0x6fc00000,0x400000)
if lib.fdt_path_offset(buf,b'/reserved-memory')<0:
    node('/','reserved-memory',ranges=b'',**{'#address-cells':2,'#size-cells':2})
node('/reserved-memory','video@6fc00000',reg=reg,**{'no-map':b''})
if sys.argv[1]!='framebuffer':
    # Explicit identity mapping for /chosen child addresses.
    chosen=use('path_offset',buf,b'/chosen')
    for key,data in [(b'#address-cells',struct.pack('>I',2)),(b'#size-cells',struct.pack('>I',2)),(b'ranges',b'')]:
        use('setprop',buf,chosen,key,data,len(data))
node('/chosen','framebuffer@6fc00000',compatible='simple-framebuffer',reg=reg,
     width=480,height=320,stride=1440,format='r8g8b8',status='okay')
use('pack',buf)
(here/'display.dtb').write_bytes(buf.raw[:struct.unpack_from('>I',buf.raw,4)[0]])
