#!/usr/bin/env python3
"""One QEMU, one loopback-only forward. Preserve guest serial and HTTP bytes."""
import sys, subprocess as sp, time, socket, signal, shlex, re, json, os
from pathlib import Path
o=Path(__file__).resolve().parent
w=o.parent/'_work'
k=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
def stop(signum,frame): raise SystemExit(128+signum)
for s in (signal.SIGHUP,signal.SIGTERM): signal.signal(s,stop)
def note(s):
    print(time.strftime('%FT%T%z'),s,flush=True)
def save(name,b):
    (o/name).write_bytes(b)
def snapshot(name):
    p=sp.run(['pgrep','-a','qemu-system'],capture_output=True)
    save(name,b''.join(line for line in p.stdout.splitlines(True) if os.fsencode(str(w)+'/') in line))
    return p.stdout
def request(port,route,name):
    cmd=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','10','-sS','--http1.1','--raw','-i','-v','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}'+route]
    note(shlex.join(cmd))
    cp=sp.run(cmd,capture_output=True)
    save(name+'.txt',cp.stdout)
    save(name+'.stderr',cp.stderr)
    note(f'{route} curl_rc={cp.returncode} size={len(cp.stdout)} status={cp.stdout.splitlines()[:1]!r}')
    return cp.stdout
def ss(port):
    return sp.run(['ss','-ltnp','sport','=',f':{port}'],capture_output=True).stdout
before=snapshot('before-malta.txt')
if os.fsencode(str(w)+'/') in before: raise RuntimeError('This workspace already has a VM')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
cmd=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256','-smp','1','-accel','tcg','-display','none','-monitor','none','-serial','stdio','-no-reboot',
     '-kernel',str(k),'-initrd',str(w/'malta.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/lab/pre-init.sh rootfstype=ramfs loglevel=7 panic=1',
     '-nic',f'user,restrict=on,model=pcnet,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80']
note(shlex.join(cmd))
(o/'malta-argv.txt').write_text(shlex.join(cmd)+'\n')
log=o/'console.log'
with log.open('wb') as out,(o/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=out,stderr=err)
    start=time.monotonic()
    try:
        (w/'malta.pid').write_text(str(p.pid))
        note(f'pid={p.pid} host_port={port}')
        while p.poll() is None and time.monotonic()-start < 95:
            time.sleep(.4)
            if log.stat().st_size>16*1024*1024: raise RuntimeError('serial overflow')
            raw=log.read_bytes()
            if b'=== LAB: ready for GET ===' in raw or b'Kernel panic' in raw: break
        raw=log.read_bytes()
        note(f'elapsed={time.monotonic()-start:.1f} rcS_returned={b"vendor rcS returned" in raw} readiness_marker={b"ready for GET" in raw} qemu_exit={p.poll()}')
        if p.poll() is None:
            ssout=ss(port)
            save('host-ss.txt',ssout)
            if f'pid={p.pid},'.encode() in ssout:
                body=request(port,'/','probes')
                if b'index.htm' in body and body.startswith(b'HTTP/'):
                    request(port,'/index.htm','index-htm')
            time.sleep(3)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(7)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        note(f'QEMU exit={p.returncode}')
        snapshot('after-malta.txt')
        save('ss-after.txt',ss(port))
        raw=log.read_bytes()
        m=re.search(rb'=== GUEST_NET_BEGIN ===.*?=== GUEST_NET_END ===[^\n]*\n',raw,re.S)
        if m: save('netstat.txt',m.group())
        elif b'=== GUEST_STATE_BEGIN ===' in raw:
            save('netstat.txt',raw[raw.rindex(b'=== GUEST_STATE_BEGIN ==='):])
