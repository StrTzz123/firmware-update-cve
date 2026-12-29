#!/bin/bash
set -eu
D="$O/native"
mkdir -p "$D"
# Supply the BIX load / entry values to the Malta ELF loader, without changing the payload.
python - <<'PY'
from pathlib import Path
import os,struct
w=Path(os.environ['W'])
b=next((w/'zip').glob('*.bix')).read_bytes()
load,entry=struct.unpack_from('>II',b,16)
d=(w/'vmlinux_org.bin').read_bytes()
assert (load,entry)==(0x80000000,0x8026b000)
ident=b'\x7fELF\x01\x02\x01'+bytes(9)
header=struct.pack('>16sHHIIIIIHHHHHH',ident,2,8,1,entry,52,0,0x50001001,52,32,1,0,0,0)
ph=struct.pack('>8I',1,4096,load,load,len(d),len(d),7,4096)
(w/'stock.elf').write_bytes((header+ph).ljust(4096,b'\0')+d)
PY
readelf -hl "$W/stock.elf" >"$D/elf-wrapper.txt"
qemu-system-mips -machine help >"$D/machines.txt"
q=(/usr/bin/qemu-system-mips -M malta -cpu 24Kf -m 256M -smp 1 -accel tcg,thread=single -nodefaults -display none -monitor none -serial stdio -nic none -no-reboot -kernel "$W/stock.elf" -append 'console=ttyS0,115200 earlyprintk loglevel=8' -pidfile "$W/native.pid")
printf '%q ' "${q[@]}" >"$D/qemu.cmd"; echo >>"$D/qemu.cmd"
date -u >"$D/run.log"
rc=0
timeout --kill-after=4s 16s "${q[@]}" < /dev/null >"$D/console.log" 2>"$D/qemu.stderr" &
runner=$!
sleep 1
pgrep -a qemu-system | grep -F "$W/stock.elf" >"$D/process.txt" || :
wait "$runner" || rc=$?
echo "timeout_exit=$rc" >>"$D/run.log"
wc -c "$D/console.log" >>"$D/run.log"
date -u >>"$D/run.log"
