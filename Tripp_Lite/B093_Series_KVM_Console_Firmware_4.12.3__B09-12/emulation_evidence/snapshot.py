import os,re
from pathlib import Path
o=Path(os.environ['O'])
raw=(o/'guest.log').read_bytes() or (o/'console.log').read_bytes()
snaps=re.findall(br'=== SNAP [\d.]+ .*?=== END SNAP ===\r?\n',raw,re.S)
if not snaps: raise SystemExit('no complete snapshot')
snap=snaps[-1]
(o/'guest-last.txt').write_bytes(snap)
(o/'netstat.txt').write_bytes(re.search(br'=== NETSTAT ===\r?\n(.*?)=== END NETSTAT ===',snap,re.S).group(1))
(o/'interfaces.txt').write_bytes(snap.split(b'=== NETSTAT ===')[0])
(o/'processes.txt').write_bytes(snap.split(b'=== END NETSTAT ===')[1].lstrip(b'\r\n').split(b'migrations:')[0])
