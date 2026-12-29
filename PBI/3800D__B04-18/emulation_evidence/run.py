#!/usr/bin/env python3
"""Run one SH4 guest, save both serial ports and only probe the assigned loopback port."""
import datetime, re, hashlib, json, os, pathlib, shlex, signal, socket, subprocess as sp, sys, time
P = pathlib.Path
w, o = P(os.environ['W']), P(os.environ['O'])
mode = sys.argv[1]
if mode not in ('3800D', 'target'):
    raise ValueError(mode)
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def interrupted(signum, frame):
    raise SystemExit(128 + signum)
for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, interrupted)
def dump():
    (o/'result.json').write_text(json.dumps(info, indent=2, ensure_ascii=False)+'\n')
def serial():
    p = o/'console.log'
    return p.read_bytes() if p.exists() else b''
port = None
net = 'user,id=lan,restrict=on,ipv6=off,net=10.10.70.0/24,host=10.10.70.2'
if mode == 'target':
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    net += f',hostfwd=tcp:127.0.0.1:{port}-10.10.70.48:80'
cmd = ['qemu-system-sh4','-name','B04-18-SH4-'+mode,'-machine','r2d','-m','64M','-accel','tcg',
       '-no-reboot','-display','none','-monitor','none','-serial','file:'+str(o/'scif0.log'),
       '-serial','file:'+str(o/'console.log'),'-kernel',str(w/'kernel/zImage'),
       '-initrd',str(w/f'guest-{mode}.cpio.gz'),'-append',
       'console=ttySC1,115200 noiotrap rootfstype=ramfs rdinit=/init panic=-1 loglevel=7',
       '-netdev',net,'-device','rtl8139,netdev=lan,addr=02,mac=52:54:00:04:18:01']
(o/'qemu.command').write_text(shlex.join(cmd)+'\n')
info = dict(arch='sh4',package=mode+'.tgz',boot='R2D with replacement kernel and initramfs',
            start=now(),host_port=port,probes=[])
if port:
    info['forward'] = f'127.0.0.1:{port} -> 10.10.70.48:80/tcp'
def probe():
    ss = ['ss', '-lntp', 'sport', '=', ':'+str(port)]
    (o/'ss.command').write_text(shlex.join(ss)+'\n')
    with (o/'host-ss.txt').open('wb') as f:
        sp.run(ss, stdout=f, stderr=sp.STDOUT, timeout=5)
    # Follow the frame, its JavaScript and read-only startup request. Fetch static upgrade UI only.
    pages = [('probes','/'), ('blank','/blank.html'), ('blank-js','/js/blank.js'),
             ('upgrade','/upgrade.html'), ('upgrade-js','/js/upgrade.js'),
             ('chi-upgrade','/chi/upgrade.html'),
             ('top-menu','/cgi-bin/top_menu0.cgi?cur_time='+str(int(time.time()*1000)))]
    doc = w/'target/target/web/apache/htdocs'
    with (o/'curl.command').open('w') as cmds:
        for name, path in pages:
            args = ['curl','-q','--noproxy','*','-i','-sS','--http1.1','--raw','--connect-timeout','2',
                    '--max-time','6','-H','Host: 192.168.0.1','-H','Connection: close',
                    f'http://127.0.0.1:{port}{path}']
            print(shlex.join(args), file=cmds, flush=True)
            result = sp.run(args, capture_output=True, timeout=10)
            raw = result.stdout
            (o/(name+'.txt')).write_bytes(raw)
            (o/('curl.stderr' if name=='probes' else name+'.stderr')).write_bytes(result.stderr)
            header, sep, body = raw.partition(b'\r\n\r\n')
            record = dict(request='GET '+path, curl_exit=result.returncode, raw=name+'.txt',
                          status=header.partition(b'\r\n')[0].decode('latin1'), response_bytes=len(raw),
                          raw_body_bytes=len(body), raw_body_sha256=hashlib.sha256(body).hexdigest())
            if name != 'top-menu':
                origin = doc/('index.html' if path=='/' else path[1:])
                record['body_equal_firmware_file'] = bool(sep) and body == origin.read_bytes()
            info['probes'].append(record)
            dump()
with (o/'qemu.log').open('wb') as logs:
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=logs, stderr=sp.STDOUT)
    try:
        info['pid'] = vm.pid
        dump()
        deadline = time.monotonic()+90
        while vm.poll() is None and time.monotonic()<deadline:
            data = serial()
            if port and b'===== HTTP READY CHECK =====' in data:
                info['checkpoint'] = now()
                probe()
                break
            if b'Kernel panic' in data or b'===== GUEST DONE =====' in data:
                break
            time.sleep(.2)
        try:
            vm.wait(timeout=28 if info['probes'] else 3)
        except sp.TimeoutExpired:
            pass
    finally:
        if vm.poll() is None:
            info['terminated_by_runner'] = True
            vm.terminate()
            try: vm.wait(timeout=4)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        info['qemu_exit'] = vm.returncode
        info['end'] = now()
        data = serial()
        info['guest_done'] = b'===== GUEST DONE =====' in data
        info['kernel_unpack_error'] = b'Initramfs unpacking failed' in data
        info['vendor_init_error'] = b'Unable to find stsys device' in data or b'Unable to initialize stbuffer' in data
        rc = re.search(rb'(CB7102|5200p)[.]bin rc=([0-9]+)', data)
        info['main_exit'] = int(rc.group(2)) if rc else None
        for key, filename in [('netstat','netstat.txt'),('network','interfaces.txt'),
                              ('main output','main.log'),('Apache log','apache.log')]:
            section = data.partition(f'===== {key} start ====='.encode())[2].partition(b'\n')[2]
            part, end, _ = section.partition(f'===== {key} end ====='.encode())
            if end: (o/filename).write_bytes(part)
        dump()
print((o/'result.json').read_text())
