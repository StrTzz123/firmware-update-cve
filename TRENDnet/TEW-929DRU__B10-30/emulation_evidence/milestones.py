"""Index observed boot progress. Rows are samples, not exact time of socket creation."""
import re,sys
from pathlib import Path
for name in sys.argv[1:]:
 p=Path(name)
 log=(p/'observe.log').read_bytes().replace(b'\r',b'')
 with (p/'milestones.tsv').open('w') as fh:
  print('snapshot','guest_uptime_s','rc.local_marker','init_complete_in_tail','uhttpd_listeners','other_sockets',sep='\t',file=fh)
  for n,raw in re.findall(rb'=== SNAP ([0-9]+) ===\n(.*?)=== END SNAP \1 ===',log,re.S):
   raw=raw.decode(errors='replace')
   lines=raw.splitlines()
   sock=[l.split() for l in lines if l.startswith(('tcp ','udp '))]
   def fmt(r): return r[0]+' '+r[3]+' '+r[-1]
   print(n.decode(),lines[0].split()[0],int('rc.local start_time present' in raw),int('procd: - init complete -' in raw),', '.join(fmt(r) for r in sock if 'uhttpd' in r[-1]),', '.join(fmt(r) for r in sock if 'uhttpd' not in r[-1]),sep='\t',file=fh)
