"""Emit a small newc archive for the four character nodes in the supplied UBIFS."""
import sys
def add(index,name,mode,major=0,minor=0):
    name = name.encode()+b'\0'
    fields=(index,mode,0,0,1,0,0,0,0,major,minor,len(name),0)
    rec=b'070701'+b''.join(('%08x'%v).encode() for v in fields)+name
    sys.stdout.buffer.write(rec+b'\0'*(-len(rec)%4))
add(1,'dev/console',0o20664,5,1)
add(2,'dev/null',0o20666,1,3)
add(3,'dev/ttyAMA0',0o20664,204,64)
add(4,'dev/ttyAMA1',0o20664,204,65)
add(5,'TRAILER!!!',0)
