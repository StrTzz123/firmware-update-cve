#!/usr/bin/env python3
"""Build the evidence index without changing the individual captures."""
from pathlib import Path
import json,hashlib,re,os,sys
D=Path.cwd()
O=Path(__file__).resolve().parent
def raw(name):return (O/name).read_bytes()
def txt(name):return raw(name).decode('utf-8','replace')
def digest(b):return hashlib.sha256(b).hexdigest()
runs={m:json.loads(txt('run.'+m+'.json')) for m in ('original','compat','stock')}
idx=(D/'_work/rootfs/sqfs/home/web/index.html').read_bytes()
summary={}
with (O/'probes.txt').open('wb') as f:
    for tag,r in runs.items():
        summary[tag]=[]
        for stage in ('probe','landing','final'):
            if stage not in r:continue
            base='curl-'+stage+'.'+tag
            response,err=raw(base+'.out'),raw(base+'.err')
            m=r[stage]
            assert len(response)==m['bytes']
            f.write(('===== '+base+' | exit='+str(m['exit'])+' =====\n'+m['command']+'\n[stdout]\n').encode())
            f.write(response)
            f.write(b'\n[stderr]\n'+err+b'\n')
            record={'stage':stage,**m,'stdout':base+'.out','stderr':base+'.err','raw_sha256':digest(response)}
            if stage!='landing':
                record['body_matches_index_html']=response.partition(b'\r\n\r\n')[2]==idx
            else:
                record['has_login_form_controls']=all(x in response for x in (b'login_model_info',b'name="username"',b'type="password"'))
            summary[tag].append(record)
g=txt('guest.stock.txt')
with (O/'netstat.txt').open('wb') as f:
    for stage in ('probe','final'):
        f.write(('[host] ss -lntp sport = '+str(runs['stock']['host_port'])+' ('+stage+')\n').encode())
        f.write(raw('ss-'+stage+'.stock.txt'))
    f.write(b'\n[guest] ttyS1 capture with ifconfig, ps, /proc/net and socket ownership\n')
    f.write(raw('guest.stock.txt'))
(O/'console.log').write_bytes(raw('console.stock.log'))
bound={}
for stage,block in re.findall(r'=== BEGIN (\w+) ===(.*?)=== END \1 ===',g,flags=re.S):
    bound[stage]=[dict(proto=p,local_hex=a,port=int(n),pid=int(pid),name=name) for p,a,n,pid,name in re.findall(
        r'\[bound\] (\w+) addr=(\w+) port=(\d+) state=0A inode=\d+ pid/name=(\d+)/(\S+)',block)]
ok=all(x['exit']==0 and x['first_line']=='HTTP/1.1 200 OK' and x.get('body_matches_index_html',x.get('has_login_form_controls')) for x in summary['stock']) and len(summary['stock'])==3
native=(O/'boot.json').exists()
data={'source':'Derived by report.py from raw captures. Manual stock run uses a substitute kernel and a helper. See harness separately.',
      'sample_sha256':txt('before.sha256').split()[0],
      'arch':'mipseb','kernel':'4.19.0-21-4kc-malta','web_daemon':'/bin/boa','web_manually_started':'[lab] direct /bin/boa' in g,
      'harness':{'exit':int(txt('boot.exit')),'json_emitted':native,'outcome':None,'log':'boot.log','kernel_panic':'Kernel panic' in txt('boot.log'),'argv':'harness.argv'},
      'outcome':'PartialBoot' if ok else 'CheckLogs','full_system_verified':False,'web_entry_verified':ok,
      'host_port':runs['stock']['host_port'],'guest':runs['stock']['guest'],'listeners':bound,'index_html_sha256':digest(idx),
      'probes':summary['stock'],'all_runs':runs,'all_manual_vms_closed':all(r['vm_exit'] is not None and not r['remaining_this_run'] for r in runs.values())}
if native:
    data['harness']['outcome']=json.loads(txt('boot.json')).get('outcome')
dest=O/('summary.json' if native else 'boot.json')
dest.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print(dest.name, data['outcome'],data['web_entry_verified'],data['all_manual_vms_closed'])
