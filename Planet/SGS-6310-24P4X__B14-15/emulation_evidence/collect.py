"""Summarize local run logs and export the last run's raw evidence verbatim."""
import json,re,shutil,subprocess
from datetime import datetime
from pathlib import Path
out=Path('out')
runs=[]
for log in (out.glob('*/run.log')):
    raw=log.read_text()
    pid=re.search(r'(?m)^(\S+) pid (\d+) port (\d+)$',raw)
    end=re.search(r'(?m)^(\S+) QEMU exit (-?\d+)$',raw)
    if not (pid and end): raise RuntimeError(f'missing process exit record {log}')
    d=log.parent
    uart=d/'uart0.log'
    runs.append((pid[1],end[1],d.name,int(pid[2]),int(pid[3]),int(end[2]),
        uart.stat().st_size if uart.exists() else 0,
        ','.join(re.findall(r'curl exit (\d+)',raw)) or '-'))
runs.sort()
with (out/'runs.tsv').open('w') as fp:
    print('start','end','name','pid','host_port_requested','qemu_exit','uart0_bytes','curl_exit',sep='\t',file=fp)
    for row in runs:print(*row,sep='\t',file=fp)
for before,after in zip(runs,runs[1:]):
    if datetime.fromisoformat(before[1])>datetime.fromisoformat(after[0]):
        raise RuntimeError('overlap: '+before[2]+' / '+after[2])
q=subprocess.run(['pgrep','-a','qemu-system'],stdout=subprocess.PIPE,text=True)
if q.returncode not in (0,1):raise RuntimeError('pgrep failed')
live={int(line.split()[0]):line.split()[1] for line in q.stdout.splitlines()}
with (out/'qemu.after.txt').open('w') as fp:
    print(datetime.now().astimezone().isoformat(), 'pgrep -a qemu-system (PID and executable only)',file=fp)
    for k,v in live.items():print(k,v,file=fp)
    print('Matching recorded QEMU PIDs:',sorted(set(r[3] for r in runs)&live.keys()), file=fp)
    print('Recorded process lifetimes do not overlap.',file=fp)
if set(r[3] for r in runs)&live.keys():raise RuntimeError('check live QEMU PID')
src=out/'confirm'
if src.exists():
    for name in ('netstat.txt','probes.txt','probes_early.txt','uart0.log','monitor.txt','stderr.log'):
        if (src/name).exists():
            target={'uart0.log':'console.log','stderr.log':'qemu.stderr.log'}.get(name,name)
            shutil.copyfile(src/name,out/target)
    uart=(src/'uart0.log').read_bytes()
    entry=next(item for item in runs if item[2]=='confirm')
    probe={}
    for name in ('probes_early.txt','probes.txt'):
        if not (src/name).exists():continue
        data=(src/name).read_text(errors='replace')
        probe[name]={'http_status_lines':re.findall(r'(?m)^< (HTTP/[^\n]+)',data),
            'error':next((s for s in data.splitlines() if s.startswith('curl: ')),None)}
    summary={'harness_outcome':json.loads((out/'boot.json').read_text()).get('outcome'),
      'manual_run':'confirm','arch':'MIPS32 BE','cpu':'34Kf','emulated_flash':'volatile 32 MiB initially FF',
      'host_port':entry[4],'host_bind':'127.0.0.1','guest_forward_target':'192.168.0.1:80',
      'uart_bytes':len(uart),'uart_markers':[s for s in ['System startup OK','Hardware profile not exist!',
          'Exception Type:2-TLB miss exception','System is rebooting','System reboot stub done'] if s.encode() in uart],
      'probes':probe,'qemu_exit':entry[5],'guest_listener_inventory':None}
    (out/'manual.json').write_text(json.dumps(summary,indent=2)+'\n')
