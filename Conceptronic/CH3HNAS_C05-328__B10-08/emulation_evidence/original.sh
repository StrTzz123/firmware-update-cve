#!/bin/bash
set -eu
source "$HOME/lab_runs/B10-08/out/env.sh"
{
date -Is
qemu-system-arm --version
qemu-system-arm -machine help
file _work/parts/uImage.bin _work/parts/bootfs.bin
"$PY" - <<'PY'
from pathlib import Path
import zlib
k=Path('_work/parts/uImage.bin').read_bytes()
Path('_work/kernel.raw').write_bytes(zlib.decompress(k[13284:],31))
PY
strings _work/kernel.raw | grep -E '^(Linux version |ARM926EJ-S$|OXNAS$|arch/arm/mach-oxnas/)' | head -18
sha256sum "$K"/vmlinuz-6.1.0-50-armmp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko
go version; curl --version; cpio --version
} >"$O/platform.txt"
"$PY" - <<'PY'
from pathlib import Path
import subprocess as sp,time,shlex,json,os
o=Path(os.environ["O"])
cmd=['qemu-system-arm','-name','B10-08-original','-M','virt,highmem=off','-cpu','cortex-a15','-m','512M','-smp','1','-accel','tcg,thread=single','-no-reboot','-nodefaults','-no-user-config','-display','none','-monitor','none','-qmp','stdio','-serial','file:'+str(o/'original-console.log'),'-nic','none','-kernel','_work/parts/uImage.bin','-initrd','_work/parts/bootfs.bin','-append','console=ttyS0,115200 console=ttyAMA0,115200 root=/dev/ram0 rw loglevel=8']
(o/'original.argv').write_text(shlex.join(cmd)+'\n')
with (o/'original.stderr').open('wb') as log, (o/'original.qmp').open('wb') as qmp:
    p=sp.Popen(cmd,stdin=sp.PIPE,stdout=qmp,stderr=log)
    (o/'original.pid.txt').write_text(str(p.pid)+'\n')
    try:
        for pause,obj in [(0.5,{'execute':'qmp_capabilities'}),(2,{'execute':'human-monitor-command','arguments':{'command-line':'info registers'}}),(6,{'execute':'human-monitor-command','arguments':{'command-line':'info registers'}}),(0.2,{'execute':'query-status'}),(0.1,{'execute':'quit'})]:
            time.sleep(pause)
            if p.poll()!=None: break
            p.stdin.write(json.dumps(obj).encode()+b'\n');p.stdin.flush()
        p.wait(timeout=5)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=4)
            except sp.TimeoutExpired: p.kill(); p.wait()
        (o/'original.exit').write_text(str(p.returncode)+'\n')
PY
