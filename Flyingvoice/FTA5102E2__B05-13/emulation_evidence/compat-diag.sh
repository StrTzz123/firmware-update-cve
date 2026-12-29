#!/bin/bash
set -euo pipefail
lab=_work/rootfs/lab
mkdir -p "$lab"/diag "$lab"/state
clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -mno-abicalls -fno-pic -c out/nic.S -o _work/nic.o
ld.lld -m elf32ltsmip -static -e _start _work/nic.o -o "$lab"/nic
diag="$HOME/datasets/ac1206/squashfs-root"
cp "$diag"/bin/busybox "$lab"/diag/netstat
cp -L "$diag"/lib/{ld-uClibc.so.0,libc.so.0,libcrypt.so.0,libm.so.0} "$lab"/diag/
# Give only the external netstat applet its matching dynamic loader.
cp "$lab"/diag/ld-uClibc.so.0 "$lab"/diag/ld.so
"$PY" - "$lab/diag/netstat" <<'DIAG_PY'
import sys,struct,pathlib
p=pathlib.Path(sys.argv[1])
data=bytearray(p.read_bytes())
start=struct.unpack_from("<I",data,28)[0]
size,count=struct.unpack_from("<HH",data,42)
for i in range(count):
    typ,off,_,_,n=struct.unpack_from("<IIIII",data,start+i*size)
    if typ==3:
        assert data[off:off+n].rstrip(b'\0')==b'/lib/ld-uClibc.so.0'
        interp=b'/lab/diag/ld.so\0'
        assert len(interp)<=n
        data[off:off+n]=interp.ljust(n,b'\0')
        p.write_bytes(data)
        break
else:
    raise ValueError("missing PT_INTERP on diagnostic BusyBox")
DIAG_PY
if [[ -f out/nvram.c ]]; then
  clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -Os -fPIC -fno-builtin -ffreestanding -c out/nvram.c -o _work/nvram.o
  ld.lld -m elf32ltsmip -shared --hash-style=sysv -o "$lab"/nvram.so _work/nvram.o
fi
