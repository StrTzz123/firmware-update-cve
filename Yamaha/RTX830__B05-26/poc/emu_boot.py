#!/usr/bin/env python3
"""Boot the Yamaha RTX830 firmware (loader part3.bin at 0x0f410100 + sample at 0x0f600000) on
qemu-system-arm xilinx-zynq-a9 with the lab board-wiring plugin (derived from Codex boot_arm.py).
usage: emu_boot.py <emu_base_dir> <sample> <outdir> <label>
Unmodified vendor code: part3.bin is the loader gzip-embedded in the sample; the sample is placed in
guest RAM as the external-memory firmware file and the flag byte at 0x2400c selects the external path.
"""
from pathlib import Path
import struct, json, os, subprocess, sys, socket, time, signal, shlex, threading
base, sample, outdir, label = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
W = base / '_work'
D = outdir
D.mkdir(parents=True, exist_ok=True)
qmp = base.parent / ('mq-%s.sock' % label)  # short AF_UNIX path
qmp.unlink(missing_ok=True)
(D / 'console.log').touch()
cmd = ['qemu-system-arm', '-name', 'B05-26-' + label, '-no-user-config', '-nodefaults',
       '-machine', 'xilinx-zynq-a9', '-cpu', 'cortex-a9', '-accel', 'tcg', '-smp', '2', '-m', '512M',
       '-no-reboot', '-display', 'none', '-monitor', 'none', '-pidfile', str(W / ('vm-%s.pid' % label)),
       '-serial', 'file:' + str(D / 'zynq-uart.log'),
       '-chardev', 'file,id=lab16550,path=' + str(D / 'console.log'),
       '-S', '-qmp', 'unix:' + str(qmp) + ',server=on,wait=off',
       '-plugin', str(W / 'mdio.so')]
def loader(spec): cmd.extend(['-device', 'loader,' + spec])
loader('file=%s,addr=0xf410100,force-raw=on' % (W / 'rootfs/part3.bin'))
loader('file=%s,addr=0xf600000,force-raw=on' % sample)
loader('addr=0x2400c,data=1,data-len=1')
loader('file=%s,addr=0x14000,force-raw=on' % (W / 'rom.bin'))
for cpu, addr, words in [(0, 0x1000, [0xe3a0d201, 0xe51ff004, 0x0f410100]),
                         (1, 0x1800a200, [0xe59f000c, 0xe5901000, 0xe3510000, 0x0afffffc, 0xe59ff000, 0xf1022224, 0x3c040])]:
    for i, w in enumerate(words): loader('addr=%#x,data=%#x,data-len=4' % (addr + 4 * i, w))
    loader('addr=%#x,cpu-num=%d' % (addr, cpu))
(D / 'qemu.cmd').write_text(shlex.join(cmd) + '\n')
def abort(*a): raise SystemExit('interrupted')
for s in [signal.SIGHUP, signal.SIGINT, signal.SIGTERM]: signal.signal(s, abort)
result = {'label': label, 'sample': str(sample), 'sample_sha256': subprocess.run(['sha256sum', str(sample)], stdout=subprocess.PIPE).stdout.split()[0].decode(),
          'machine': 'xilinx-zynq-a9 + lab plugin', 'arch': 'ARMv7-A A32 little-endian (Cortex-A9 x2, TCG)'}
with open(D / 'monitor.log', 'wb') as m, open(D / 'stdout.log', 'wb') as std:
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=std, stderr=subprocess.PIPE)
    try:
        print('QEMU pid', p.pid, flush=True)
        t = threading.Thread(target=lambda: (D / 'qemu.stderr').write_bytes(p.stderr.read()), daemon=True); t.start()
        sock = socket.socket(socket.AF_UNIX); sock.settimeout(6)
        for _ in range(200):
            if p.poll() is not None: raise RuntimeError('qemu stopped before start')
            try: sock.connect(str(qmp)); break
            except (FileNotFoundError, ConnectionRefusedError): time.sleep(.05)
        stream = sock.makefile('rb')
        def recv():
            line = stream.readline()
            if not line: raise RuntimeError('QMP EOF')
            m.write(line); m.flush(); return json.loads(line)
        def send(op, args={}):
            msg = json.dumps(dict(execute=op, arguments=args)).encode() + b'\n'
            m.write(b'>>> ' + msg); sock.sendall(msg)
            while True:
                obj = recv()
                if 'error' in obj: raise RuntimeError(obj)
                if 'return' in obj: return obj['return']
        def hmp(c): return send('human-monitor-command', {'command-line': c})
        recv(); send('qmp_capabilities')
        pcs = []
        with open(D / 'registers.txt', 'w') as reg:
            for secs in [0, 1, 3, 6, 10, 15, 20]:
                if secs:
                    send('cont'); time.sleep(secs); send('stop')
                r = hmp('info registers')
                pc = r.split('R15=')[-1][:8]
                pcs.append((secs, pc))
                print('after +%d s: PC=%s' % (secs, pc), flush=True)
                reg.write('=== +%ds ===\n%s\n' % (secs, r))
        def mem(addr, n):
            path = W / ('read-%s.bin' % label); path.unlink(missing_ok=True)
            send('memsave', dict(val=addr, size=n, filename=str(path))); return path.read_bytes()
        klog = b''
        try:
            ptr = struct.unpack('<I', mem(0x04d41e88 + 0x14, 4))[0]
            print('log pointer', hex(ptr))
            if 0x10000 < ptr < 0x1ffffff0:
                end, start, cap = struct.unpack('<III', mem(ptr, 12))
                print('end,start,size', hex(end), hex(start), hex(cap))
                if 12 < cap <= 0x1000000 and (end - start) & 0xffffffff <= cap - 12:
                    data = mem(ptr + 12, cap - 12)
                    outb = bytearray()
                    for j in range((end - start) & 0xffffffff):
                        outb.append(data[((start + j) & 0xffffffff) % (cap - 12)])
                    klog = bytes(outb); (D / 'kernel.log').write_bytes(klog)
        except (RuntimeError, OSError, ValueError, struct.error) as err:
            print('log capture:', err)
        send('quit'); p.wait(timeout=8)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=4)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        qmp.unlink(missing_ok=True)
        (D / 'qemu.exit').write_text(str(p.returncode) + '\n')
con = (D / 'console.log').read_bytes()
result.update(qemu_pid=p.pid, qemu_exit=p.returncode, pc_timeline=pcs,
              serial_bytes=len(con), serial_banner=[l for l in con.replace(b'\0', b'').decode('latin1').splitlines() if 'RTX830' in l],
              kernel_is_up=b'kernel is up.' in klog, core_startup_complete=b'Core startup complete.' in klog,
              ramlog_bytes=len(klog), ramlog_has_KERNEL_PANIC=b'KERNEL PANIC' in klog)
(D / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
