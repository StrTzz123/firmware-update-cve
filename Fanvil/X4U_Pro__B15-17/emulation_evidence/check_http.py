#!/usr/bin/env python3
"""Compare preserved HTTP response bodies to files in this sample, allowing CGI LF headers."""
from pathlib import Path
import os, hashlib, json, re
base = Path.home()/'lab_runs/B15-17'
out = Path(os.environ.get('B15_RESULTS',base/'out'))
web = base/'_work/rootfs/webroot'
def body(data):
    return re.split(br'\r?\n\r?\n',data,1)[1]
boot = json.loads((out/'boot.json').read_text()) if (out/'boot.json').exists() else {}
if boot.get('probes') and boot['probes'][0].get('resp_head'):
    raw = boot['probes'][0]['resp_head'].encode('latin-1')
    print('helper GET / matches /webroot/index.html:',body(raw)==(web/'index.html').read_bytes())
summary = json.loads((out/'http_summary.json').read_text())
files = ['index','top','navigation','status','upgrade','upgrade_html']
responses = {}
for name,entry in zip(files,summary['requests']):
    data = (out/'http'/(name+'.http')).read_bytes()
    if not re.search(br'\r?\n\r?\n',data):
        print(name,'no complete headers'); continue
    b = responses[name] = body(data)
    entry['body_bytes'] = len(b)
    entry['body_sha256'] = hashlib.sha256(b).hexdigest()
    if not entry['path'].startswith('/cgi-bin/'):
        src = web/('index.html' if entry['path']=='/' else entry['path'][1:])
        entry['matches_firmware'] = src.read_bytes()==b
    print(name,entry['status'],len(b),entry.get('matches_firmware','CGI'),entry['body_sha256'])
if 'status' in responses and 'upgrade' in responses:
    print('status and upgrade CGI bodies identical:', responses['status']==responses['upgrade'])
    print('CGI includes /html/upgrade.html:',(web/'html/upgrade.html').read_bytes() in responses['upgrade'])
    print('CGI template version placeholder present:',b'$upgrade/activename$' in responses['upgrade'])
(out/'http_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
