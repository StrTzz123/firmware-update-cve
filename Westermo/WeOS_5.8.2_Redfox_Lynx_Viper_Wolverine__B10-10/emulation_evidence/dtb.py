#!/usr/bin/env python3
"""Read only partition labels and reg cells from the Dagger default FDT."""
import struct
from pathlib import Path
base=Path("_work/Dagger")
path=(base/"boot/default/device-tree.dtb").resolve()
assert path.is_relative_to(base.resolve())
d=path.read_bytes()
print(path)
magic,size,block,strings=struct.unpack_from(">4I",d)
assert magic == 0xd00dfeed
pos=block
stack=[]
props={}
def string(off):
    return d[off:d.index(0,off)].decode('ascii')
while pos < size:
    tag,=struct.unpack_from(">I",d,pos)
    pos+=4
    if tag == 1:
        name=string(pos)
        pos=(pos+len(name)+4)&~3
        stack.append(name)
        props={}
    elif tag == 2:
        if stack[-1].startswith("partition@"):
            print("/".join(stack), props.get("label",b"").rstrip(b"\0").decode(),
                  *(hex(x) for x in struct.unpack(">II",props["reg"])),
                  "read-only" if "read-only" in props else "")
        stack.pop()
        props={}
    elif tag == 3:
        length,key=struct.unpack_from(">II",d,pos)
        pos+=8
        props[string(strings+key)]=d[pos:pos+length]
        pos=(pos+length+3)&~3
    elif tag == 9: break
    elif tag != 4: raise ValueError(tag)
