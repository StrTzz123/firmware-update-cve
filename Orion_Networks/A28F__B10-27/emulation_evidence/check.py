from pathlib import Path
import csv, json, os
out=Path(os.environ['OUT'])
runs=list(csv.DictReader((out/'runs.tsv').open(),delimiter='\t'))
last=0.0
with (out/'verification.txt').open('w') as fp:
    for r in runs:
        d=out/r['run']
        log=[json.loads(s) for s in (d/'qmp.log').read_text().splitlines() if s.startswith('{')]
        ticks=[n['timestamp']['seconds']+n['timestamp']['microseconds'] * 1e-6 for n in log if 'timestamp' in n]
        assert min(ticks)>last and any(n.get('event')=='SHUTDOWN' for n in log),d
        last=max(ticks)
        assert r['QEMU_exit']=='0' and not any('error' in n for n in log),d
        print(f"{d.name} PID {r['PID']} first event {min(ticks):.6f} last {last:.6f} SHUTDOWN, rc=0",file=fp)
    print('Sequential QMP event intervals verified for',len(runs),'VMs',file=fp)
    for dest,source in [('bootstrap.log','modelromirq10fatwait/uart.log'),('console.log','modelirq11netlong/uart.log'),('netstat.txt','modelirq11netcheck/netstat.txt'),('probes.txt','modelirq11netcheck/probes.txt'),('probes-early.txt','modelirq11netcheck/early-probes.txt'),('usernet.txt','modelirq11netcheck/usernet.txt')]:
        assert (out/dest).read_bytes()==(out/source).read_bytes(),dest
        print('identical',dest,source,file=fp)
