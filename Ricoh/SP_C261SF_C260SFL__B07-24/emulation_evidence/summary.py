"""Build a short index, retaining the exact raw logs in each subdirectory."""
import csv,re
from pathlib import Path
O=Path(__file__).resolve().parent
with (O/'runs.tsv').open('w') as out:
    w=csv.writer(out,delimiter='\t',lineterminator='\n')
    w.writerow(['run','QEMU_PID','rc','last_PC','UART_bytes','serial_bytes','ss_rows','trace_bytes','stderr_capped'])
    for d in sorted((O/'trials').glob('*-*'),key=lambda d:d.name):
        if not d.is_dir():continue
        m=(d/'monitor.txt').read_text()
        def field(pattern):
            matches=re.findall(pattern,m)
            return matches[-1] if matches else '?'
        def size(name):
            p=d/name
            return p.stat().st_size if p.exists() else 0
        total=int((d/'trace.size').read_text().split()[0])
        w.writerow([d.name,field(r'pid=(\d+)'),field(r'rc=(\d+)'),field(r'R15=(\w+)'),size('uart.log'),size('serial.log'),len((d/'ss.txt').read_bytes().splitlines()) if (d/'ss.txt').is_file() else '-',total,'yes' if total>int((d/'trace.size').read_text().split()[-2]) else 'no'])
