#!/usr/bin/env bash
# Sourced by commands.sh --original. Each test closes its own VM.
cd "$D"
{ qemu-system-arm --version; qemu-system-arm -machine help; } > "$O/machines.txt"
{ grep -E '^CONFIG_(ARCH_IPROC|MACH_|CPU_BIG_ENDIAN|CPU_ENDIAN_BE8|SERIAL_8250|CMDLINE|DEBUG_LL|VMSPLIT|IKCONFIG)' "$W/kconfig"
echo ====server.arm_virt
grep 'CONFIG_\(ARCH_VIRT\|CPU_BIG_ENDIAN\|CPU_ENDIAN\)' "$HOME/datasets/kernels/arm_virt/config-6.1.0-50-armmp"
} > "$O/platform.txt"
"$P" - "$W" "$O" <<'PY'
import sys, subprocess as s, time, shlex
from pathlib import Path
w,o=map(Path,sys.argv[1:])
args = ['qemu-system-arm','-name','B09-26-original','-M','vexpress-a15','-cpu','cortex-a15','-m','512M','-smp','1','-display','none','-audio','none','-nodefaults','-nic','none','-no-reboot','-monitor','stdio','-serial','file:'+str(o/'vendor-ring.console.log'),'-kernel',str(w/'uImage'),'-append','console=ttyS0,115200n8 maxcpus=1 mem=240M']
with open(o/'vendor-ring.qemu.log','wb') as log:
    print(shlex.join(args))
    log.write((shlex.join(args)+'\n').encode());log.flush()
    with s.Popen(args,stdin=s.PIPE,stdout=log,stderr=s.STDOUT) as proc:
        try:
            for delay in (2,4,5):
                time.sleep(delay)
                if proc.poll() is not None: break
                proc.stdin.write(b'info status\ninfo registers\n');proc.stdin.flush()
            if proc.poll() is None:
                snapshot = 'pmemsave 0x81000000 0x2000000 "' + str(w/'vendor.ram') + '"\nquit\n'
                proc.communicate(snapshot.encode(),timeout=12)
        finally:
            if proc.poll() is None: proc.kill()
            code=proc.wait()
    log.write(f'\nexit={code}\n'.encode())
PY
"$P" - "$W/vendor.ram" > "$O/original.printk.log" <<'PY'
import sys,struct
from pathlib import Path
data=Path(sys.argv[1]).read_bytes()
off=data.index(b'Booting Linux on physical CPU 0')-16
while off+16<len(data):
    stamp,n,t,env,facility,flags=struct.unpack_from('>QHHHBB',data,off)
    if not n or n<16+t+env or n%4 or n>8192: break
    sys.stdout.buffer.write(data[off+16:off+16+t]+b'\n')
    off+=n
PY
rm -f -- "$W/vendor.ram"
"$P" - "$W" "$O" <<'PY'
import sys, subprocess as s, time, shlex
from pathlib import Path
w,o=map(Path,sys.argv[1:])
args = ['qemu-system-arm','-name','B09-26-original','-M','vexpress-a15','-cpu','cortex-a15','-m','512M','-smp','1','-display','none','-audio','none','-nodefaults','-nic','none','-no-reboot','-monitor','stdio','-serial','file:'+str(o/'lpj.console.log'),'-kernel',str(w/'uImage'),'-append','console=ttyS0,115200n8 maxcpus=1 mem=240M lpj=8000000']
with open(o/'lpj.qemu.log','wb') as log:
    print(shlex.join(args))
    log.write((shlex.join(args)+'\n').encode());log.flush()
    with s.Popen(args,stdin=s.PIPE,stdout=log,stderr=s.STDOUT) as proc:
        try:
            for delay in (3,5):
                time.sleep(delay)
                if proc.poll() is not None: break
                proc.stdin.write(b'info status\ninfo registers\n');proc.stdin.flush()
            if proc.poll() is None:
                snapshot = 'pmemsave 0x81000000 0x2000000 "' + str(w/'lpj.ram') + '"\nquit\n'
                proc.communicate(snapshot.encode(),timeout=12)
        finally:
            if proc.poll() is None: proc.kill()
            code=proc.wait()
    log.write(f'\nexit={code}\n'.encode())
PY
"$P" - "$W/lpj.ram" > "$O/lpj.printk.log" <<'PY'
import sys,struct
from pathlib import Path
data=Path(sys.argv[1]).read_bytes()
off=data.index(b'Booting Linux on physical CPU 0')-16
while off+16<len(data):
    stamp,n,t,env,facility,flags=struct.unpack_from('>QHHHBB',data,off)
    if not n or n<16+t+env or n%4 or n>8192: break
    sys.stdout.buffer.write(data[off+16:off+16+t]+b'\n')
    off+=n
PY
rm -f -- "$W/lpj.ram"
