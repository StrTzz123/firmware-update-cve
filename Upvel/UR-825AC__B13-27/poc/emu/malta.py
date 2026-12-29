#!/usr/bin/env python3
"""One QEMU VM, loopback-only port forward. Boots the vendor userland on the Malta kernel, waits for the PoC
marker on the serial console, takes one HTTP probe against the vendor boa, then terminates QEMU.
usage: python3 -I malta.py <workdir> <outdir> <timeout_s>"""
import sys, subprocess as sp, time, socket, signal, shlex, os
from pathlib import Path
w=Path(sys.argv[1]).resolve(); o=Path(sys.argv[2]).resolve(); limit=float(sys.argv[3])
k=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
def stop(signum,frame): raise SystemExit(128+signum)
for s in (signal.SIGHUP,signal.SIGTERM): signal.signal(s,stop)
def note(s): print(time.strftime('%FT%T%z'),s,flush=True)
mine=os.fsencode(str(w)+'/')
before=sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout
if mine in before: raise RuntimeError('this workspace already has a VM')
(o/'qemu-before.txt').write_bytes(before)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
cmd=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256','-smp','1','-accel','tcg','-display','none','-monitor','none','-serial','stdio','-no-reboot',
     '-kernel',str(k),'-initrd',str(w/'malta.cpio.gz'),
     '-append','console=ttyS0,115200 rdinit=/lab/pre-init.sh rootfstype=ramfs loglevel=7 panic=1',
     '-nic',f'user,restrict=on,model=pcnet,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80']
note(shlex.join(cmd)); (o/'malta-argv.txt').write_text(shlex.join(cmd)+'\n')
log=o/'console.log'
def curl(route,name):
    c=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','10','-sS','--http1.1','--raw','-i','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}'+route]
    note(shlex.join(c)); cp=sp.run(c,capture_output=True)
    (o/(name+'.txt')).write_bytes(cp.stdout); (o/(name+'.stderr')).write_bytes(cp.stderr)
    note(f'{route} curl_rc={cp.returncode} size={len(cp.stdout)} status={cp.stdout.splitlines()[:1]!r}')
with log.open('wb') as out,(o/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=out,stderr=err); start=time.monotonic()
    try:
        (w/'malta.pid').write_text(str(p.pid)); note(f'pid={p.pid} host_port={port}')
        while p.poll() is None and time.monotonic()-start<limit:
            time.sleep(.5)
            if log.stat().st_size>16*1024*1024: raise RuntimeError('serial overflow')
            raw=log.read_bytes()
            if b'=== LAB: POC DONE ===' in raw or b'Kernel panic' in raw: break
        raw=log.read_bytes()
        note(f'elapsed={time.monotonic()-start:.1f} poc_done={b"POC DONE" in raw} qemu_exit={p.poll()}')
        if p.poll() is None: curl('/','http-get-root')
        time.sleep(2)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(10)
            except sp.TimeoutExpired: p.kill(); p.wait()
        note(f'QEMU exit={p.returncode}')
        (o/'qemu-after.txt').write_bytes(b''.join(l for l in sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout.splitlines(True) if mine in l))
