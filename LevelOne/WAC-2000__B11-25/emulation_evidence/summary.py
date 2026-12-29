"""Summarize actual evidence, including QEMU lifetimes and native vs assisted bring-up."""
import os,json,re,pathlib
P=pathlib.Path
R=P(os.environ['O'])
print('run\tUTC start\tUTC end\tQEMU PID\tforward to :80\tGET /\tlighttpd manual start\tIP assigned by helper\tguest reboot\tlast guest uptime (s)')
for stage in ('base','board','board2','early','trace','trace2','full'):
    loc=R/stage if stage!='full' else R
    if not (loc/'result.json').is_file():
        continue
    r=json.loads((loc/'result.json').read_text())
    c=(loc/'console.log').read_bytes()
    uptime=re.findall(rb'\+\+\+ [A-Z]+ TIME \+\+\+\s+([\d.]+)',c)
    print(stage,r['start'],r['end'],r['pid'],r['host'],next((p['status'] for p in r['probes'] if p['url']=='/'),'N/A'),b'B11: supplemental' in c,b'B11: no factory LAN' in c,b'Requesting system reboot' in c,uptime[-1].decode() if uptime else '-',sep='\t')
