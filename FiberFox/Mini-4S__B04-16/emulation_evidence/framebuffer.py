#!/usr/bin/env python3
"""Add an in-RAM 480x272 simple framebuffer for an independent compatibility run."""
from pathlib import Path
import ctypes as c, os,struct,subprocess as sp,shlex
w=Path(os.environ["W"])
orig=w/"virt.dtb"
argv=['qemu-system-arm','-M','virt,highmem=off,dumpdtb='+str(orig),'-cpu','cortex-a15','-m','512','-accel','tcg','-nodefaults','-display','none','-monitor','none','-serial','null','-nic','none','-kernel',os.environ["KDIR"]+'/vmlinuz-6.1.0-50-armmp']
print(shlex.join(argv),flush=True)
sp.run(argv,check=True,timeout=12)
f=c.CDLL('libfdt.so.1')
f.fdt_strerror.restype=c.c_char_p
d=c.create_string_buffer(len(orig.read_bytes())+16384)
def check(rc):
    if rc<0: raise RuntimeError(f.fdt_strerror(rc))
    return rc
check(f.fdt_open_into(orig.read_bytes(),d,len(d)))
def node(parent,key):
    return check(f.fdt_add_subnode(d,check(f.fdt_path_offset(d,parent)),key))
def prop(n,k,v):
    check(f.fdt_setprop(d,n,k,v,len(v)))
def word(v): return struct.pack('>I',v)
reg=struct.pack('>QQ',0x5fe00000,0x100000)
r=node(b'/',b'reserved-memory')
prop(r,b'#address-cells',word(2))
prop(r,b'#size-cells',word(2))
prop(r,b'ranges',b'')
m=node(b'/reserved-memory',b'framebuffer@5fe00000')
prop(m,b'reg',reg)
prop(m,b'no-map',b'')
a=node(b'/chosen',b'framebuffer@5fe00000')
prop(a,b'compatible',b'simple-framebuffer\0')
prop(a,b'reg',reg)
prop(a,b'width',word(480))
prop(a,b'height',word(272))
prop(a,b'stride',word(960))
prop(a,b'format',b'r5g6b5\0')
prop(a,b'status',b'okay\0')
check(f.fdt_pack(d))
size=struct.unpack_from('>I',d.raw,4)[0]
(w/'virt-fb.dtb').write_bytes(d.raw[:size])
print("DTB size",size)
