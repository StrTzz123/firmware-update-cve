"""Run the test with Landlock restricting filesystem writes to this lab (plus /dev/null)."""
import ctypes as c
import os, sys
from pathlib import Path
base=Path.home()/'lab_runs/B04-25'
assert base.resolve()==base and Path.cwd().resolve()==base
lib=c.CDLL(None,use_errno=True)
def ck(v):
    if v<0:
        err=c.get_errno()
        raise OSError(err,os.strerror(err))
    return v
if ck(lib.syscall(444,0,0,1))<3:
    raise SystemExit("Landlock ABI >= 3 required on this Linux x86_64 host")
writes=(1<<1)|sum(1<<n for n in range(4,15))
rs=ck(lib.syscall(444,c.byref(c.c_uint64(writes)),8,0))
for folder,rights in [(base,writes),('/dev/null',2|(1<<14))]:
    fd=os.open(folder,os.O_PATH|os.O_CLOEXEC)
    a=(c.c_uint64*2)(rights,fd)
    ck(lib.syscall(445,rs,1,c.byref(a),0))
    os.close(fd)
ck(lib.prctl(38,1,0,0,0))
ck(lib.syscall(446,rs,0))
os.close(rs)
os.execvp(sys.argv[1],sys.argv[1:])
