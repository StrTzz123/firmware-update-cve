#!/usr/bin/env python3
"""Launch ONE qemu-system-aarch64 VM for the B15-02 PoC and stop it when the PoC prints its end marker.
usage: run_vm.py <_work> [limit_seconds]"""
import time, os, subprocess as sp, signal, json, shlex, sys
from pathlib import Path
from datetime import datetime, timezone
W = Path(sys.argv[1]).resolve()
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 600
O = W / 'l1' / 'out'
O.mkdir(exist_ok=True)
serial = O / 'console.log'
serial.write_bytes(b'')
def log(*items):
    print(datetime.now(timezone.utc).isoformat(), *items, flush=True)
def interrupted(sig, frame):
    raise SystemExit(128 + sig)
for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, interrupted)
cmd = ['qemu-system-aarch64', '-name', 'B15-02-poc', '-no-user-config', '-nodefaults', '-machine', 'virt',
       '-cpu', 'cortex-a57', '-accel', 'tcg', '-smp', '2', '-m', '2560', '-display', 'none', '-monitor', 'none',
       '-serial', 'file:' + str(serial), '-no-reboot',
       '-netdev', 'user,id=slirp,restrict=on,ipv6=off', '-device', 'virtio-net-device,netdev=slirp',
       '-kernel', str(W / 'l1' / 'k' / 'linux'), '-initrd', str(W / 'tos.cpio'),
       '-append', 'console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init panic=-1 loglevel=4 init_debug=2']
(O / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')
log('exec', shlex.join(cmd))
t0 = time.monotonic()
with (O / 'qemu.log').open('wb') as err:
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=err, stderr=sp.STDOUT, start_new_session=True)
    log('pid', vm.pid)
    result = 'limit reached'
    try:
        while time.monotonic() - t0 < LIMIT and vm.poll() is None:
            if b'=== B15-02 PoC end ===' in serial.read_bytes():
                result = 'PoC end marker seen'
                break
            time.sleep(1)
        if vm.poll() is not None:
            result = 'VM exited by itself'
        time.sleep(4)                      # let the last console lines land
    finally:
        if vm.poll() is None:
            log('stop pid', vm.pid)
            vm.terminate()
            try:
                vm.wait(timeout=15)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
        meta = {'pid': vm.pid, 'exit': vm.returncode, 'elapsed_s': round(time.monotonic() - t0, 1), 'result': result}
        (O / 'vm.json').write_text(json.dumps(meta, indent=2) + '\n')
        log('reaped', vm.pid, vm.returncode, json.dumps(meta))
