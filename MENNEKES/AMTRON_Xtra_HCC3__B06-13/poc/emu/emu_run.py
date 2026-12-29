"""Single-VM supervisor for the B06-13 Cortex-M firmware (derived from the Codex boot_mcu.py).
usage: emu_run.py <run_name> <poc_module>   (cwd must contain _work/)
Boot flow, QEMU command line and lab board model are those of emulation_evidence/; the only
addition is board2.c (NOR command-set model). Exactly one QEMU process is started and always reaped.
"""
import time, json, subprocess as sp, os, sys, shlex, signal, threading, socket, importlib.util
from pathlib import Path
name, pocname = sys.argv[1], sys.argv[2]
out = Path('_work/runs') / name
out.mkdir(parents=True, exist_ok=False)
def log(s): print(s, flush=True)
def save(n, s): (out / n).write_text(s)
plug = os.environ.get('B0613_PLUGIN', '_work/board2.so')
cmd = ['qemu-system-arm', '-M', 'netduinoplus2', '-cpu', 'cortex-m4', '-accel', 'tcg', '-nic', 'none', '-display', 'none',
       '-monitor', 'none', '-qmp', 'stdio', '-S', '-no-reboot', '-no-shutdown',
       '-kernel', '_work/reset.bin', '-device', 'loader,file=_work/bank1.bin,addr=0x08010000,force-raw=on',
       '-plugin', plug + ',mode=final']
a, b = socket.socketpair()
os.environ['B0613_LINK'] = str(a.fileno())
fwd = {}
for g in (80, 25000):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); fwd[g] = s.getsockname()[1]
opts = 'user,id=lan0,restrict=on,ipv6=off,net=192.168.0.0/24,dhcpstart=192.168.0.100'
for g, h in fwd.items(): opts += f',hostfwd=tcp:127.0.0.1:{h}-192.168.0.100:{g}'
cmd += ['-netdev', opts, '-netdev', 'hubport,id=n0,hubid=0,netdev=lan0',
        '-netdev', f'socket,id=cable,fd={b.fileno()}', '-netdev', 'hubport,id=n1,hubid=0,netdev=cable']
for n in range(8): cmd += ['-serial', 'file:' + str(out / ('uart%d.log' % (n + 1)))]
if os.environ.get('B0613_GDB'):
    with socket.socket() as s_:
        s_.bind(('127.0.0.1', 0)); gdb_port = s_.getsockname()[1]
    cmd += ['-gdb', 'tcp:127.0.0.1:%d,server=on,wait=off' % gdb_port]
cmd += ['-d', 'nochain' if os.environ.get('B0613_NOCHAIN') else 'cpu_reset,in_asm,int,guest_errors,unimp']
save('command.txt', shlex.join(cmd) + '\n')
save('start.txt', time.strftime('%FT%T%z') + '\n')
save('forwards.json', json.dumps(fwd, indent=1) + '\n')
p = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, bufsize=0, pass_fds=(a.fileno(), b.fileno()))
a.close(); b.close()
save('pid.txt', str(p.pid) + '\n')
log('qemu pid %d, host port %d -> guest 25000' % (p.pid, fwd[25000]))
def interrupt(*x): raise KeyboardInterrupt
signal.signal(signal.SIGTERM, interrupt); signal.signal(signal.SIGHUP, interrupt)
qmp = open(out / 'qmp.jsonl', 'wb')
def trace():
    with open(out / 'trace.log', 'wb') as f:
        n = 0
        while True:
            d = p.stderr.read(65536)
            if not d: break
            if n < 16 * 1024 * 1024: f.write(d[:16 * 1024 * 1024 - n])
            n += len(d)
        save('trace-bytes.txt', str(n) + '\n')
thr = threading.Thread(target=trace, daemon=True); thr.start()
def read():
    line = p.stdout.readline()
    if not line: raise EOFError('QEMU closed QMP; see trace.log')
    qmp.write(line); qmp.flush(); return json.loads(line)
def send(op, **kw):
    p.stdin.write((json.dumps({'execute': op, 'arguments': kw}) + '\n').encode())
    while True:
        m = read()
        if 'error' in m: raise RuntimeError(m['error'])
        if 'return' in m: return m['return']
def hmp(s): return send('human-monitor-command', **{'command-line': s})
start = time.monotonic()
result = {'run': name, 'poc': pocname, 'qemu_pid': p.pid, 'host_port': fwd[25000]}
try:
    read(); send('qmp_capabilities'); send('cont')
    time.sleep(0.10); hmp('log none')
    while time.monotonic() < start + 40:
        if b'Listeners Started' in (out / 'uart5.log').read_bytes(): break
        if p.poll() is not None: raise RuntimeError('qemu exited early')
        time.sleep(0.2)
    time.sleep(1.5)
    result['listeners_at_s'] = round(time.monotonic() - start, 2)
    result['listeners_started'] = b'Listeners Started' in (out / 'uart5.log').read_bytes()
    log('listeners started: %s at %.1fs' % (result['listeners_started'], result['listeners_at_s']))
    sys.path.insert(0, str(Path('_work/poc').resolve()))
    spec = importlib.util.spec_from_file_location('poc', str(Path('_work/poc') / (pocname + '.py')))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    ctx = {'port': fwd[25000], 'out': str(out), 'hmp': hmp, 'log': log, 'work': '_work'}
    if os.environ.get('B0613_GDB'):
        import rsp
        r_ = rsp.RSP(gdb_port); r_.start(); ctx['rsp'] = r_
    result['poc'] = mod.run(ctx)
    result['status_end'] = send('query-status')
except Exception as e:
    result['error'] = repr(e)
    log('ERROR %r' % e)
finally:
    save('uart5-at-end.txt', (out / 'uart5.log').read_bytes().replace(b'\r', b'\n').decode('latin1'))
    try: send('quit')
    except Exception: pass
    try: p.wait(3)
    except sp.TimeoutExpired:
        p.terminate()
        try: p.wait(3)
        except sp.TimeoutExpired: p.kill(); p.wait()
    thr.join(3); qmp.close()
    save('exit.txt', 'pid %s, exit %s, reaped %s\n' % (p.pid, p.returncode, time.strftime('%FT%T%z')))
    (out / 'result.json').write_text(json.dumps(result, indent=1, default=str) + '\n')
    log((out / 'exit.txt').read_text().strip())
sys.exit(p.returncode)
