"""Run the host's iproute2 ss against the guest's captured /proc/net text, offline."""
from pathlib import Path
import re, os, subprocess, sys
d=Path(sys.argv[1])
root=Path(os.environ["TMPDIR"])/"snapshot"
(root/"net").mkdir(exist_ok=True,parents=True)
ss_env=dict(os.environ,PROC_ROOT=str(root))
with (d/'guest-ss.txt').open('wb') as out:
    for snap in (d/'guest.log').read_text(errors='replace').split('### SNAPSHOT')[1:]:
        if '### END' not in snap:continue
        t=snap.strip().split()[0]
        capture=snap.split('### SOCKETS')[-1]
        for proto in ['tcp','udp','tcp6','udp6']:
            txt=capture.split('/proc/net/'+proto+'\n',1)[-1].split('/proc/net/',1)[0]
            if not txt.lstrip().startswith('sl'):txt=''
            f=root/'net'/proto
            f.write_text(txt)
            ss_env['PROC_NET_'+proto.upper()]=str(f)
        out.write(f'### guest uptime {t}s | offline ss -lnut on captured /proc/net\n'.encode())
        out.flush()
        subprocess.run(['/usr/bin/ss','-lnut'],env=ss_env,stdout=out,stderr=out,check=True)
