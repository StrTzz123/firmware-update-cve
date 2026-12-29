from pathlib import Path
import re,os,sys
base=Path(os.environ['O'])
run=base/sys.argv[1]
b=(run/'observe.log').read_bytes()
snaps=re.findall(rb'=== SNAP ([0-9]+) ===\r?\n(.*?)=== END SNAP \1 ===',b,re.S)
if not snaps: raise SystemExit('No complete guest snapshot')
number,last=snaps[-1]
print('Last complete guest snapshot',number.decode(), last.splitlines()[0].decode(),'seconds (uptime, idle)')
for name,start,end in [('netstat.txt','NETSTAT','END NETSTAT'), ('interfaces.txt','IP','NETSTAT'),('processes.txt','PROCESSES','END PROCESSES')]:
    body=last.split(('=== '+start+' ===').encode(),1)[1].lstrip(b'\r\n').split(('=== '+end+' ===').encode(),1)[0]
    (run/name).write_bytes(body)
(run/'snapshot.txt').write_bytes(b'=== SNAP '+number+b' ===\n'+last)
