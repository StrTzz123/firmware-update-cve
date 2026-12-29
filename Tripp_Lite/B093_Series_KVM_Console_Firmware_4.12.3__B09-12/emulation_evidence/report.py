"""Summarise complete snapshots and retain the original per-request files."""
import hashlib, json, os, re
from pathlib import Path
o=Path(os.environ['O'])
def read(file):
    return (o/file).read_bytes()
def lines(file):
    return [x.rstrip('\r') for x in read(file).decode('utf-8','replace').rstrip('\n').split('\n')]
def sha(b):
    return hashlib.sha256(b).hexdigest()
console=read('console.log')
diag=read('guest.log') or console
snaps=re.findall(br'=== SNAP ([\d.]+) (.*?)=== END SNAP ===\r?\n',diag,re.S)
if not snaps: raise RuntimeError('No complete guest sample')
report={'firmware':'TrippLite/B093 4.12.3 a5834656',
        'sample_sha256':lines('sample.sha256')[0].split()[0],
        'mode':'bash-migrate' if (o/'rc.diff').exists() else 'stock',
        'initial_helper':json.loads(read('boot.json'))['outcome'],
        'guest_to_loopback_ports':json.loads(read('ports.json')),
        'vm_lifecycle':lines('vm.log'),
        'guest_log':'guest.log' if read('guest.log') else 'console.log',
        'snapshot_count':len(snaps), 'first_seen_guest_s':{},'probes':[]}
timeline=['uptime_s\tmigration_directory_entries\tpid1_init\tcherokee_80\tcherokee_443\teth0_dhcp\teth0_alias\thttps.005']
for time,s in snaps:
    count=re.search(br'migrations: (\d+)',s)
    tests={'pid1_init':b'/bin/init' in s,
           'cherokee_80':bool(re.search(br':80\s+[^\n]*LISTEN[^\n]*cherokee',s)),
           'cherokee_443':bool(re.search(br':443\s+[^\n]*LISTEN[^\n]*cherokee',s)),
           'eth0_dhcp':b'inet 192.168.76.10/' in s,
           'eth0_alias':b'inet 192.168.0.1/' in s,
           'https.005':b'last marker: https.005' in s}
    for key,b in tests.items():
        if b: report['first_seen_guest_s'].setdefault(key,float(time))
    timeline.append('\t'.join([time.decode(),count[1].decode() if count else '',*[str(int(b)) for b in tests.values()]]))
(o/'timeline.tsv').write_text('\n'.join(timeline)+'\n')
report['last_complete_guest_s']=float(snaps[-1][0])
report['last_migration_dir_count']=int(count[1]) if count else None
report['last_snapshot_marker_checked']=(o/'rc.diff').exists()
report['guest_listeners']=[dict(local=f[3],pid_program=f[-1],protocol=f[0]) for line in lines('netstat.txt') if line.startswith(('tcp','udp')) and len(f:=line.split())>=6]
report['config_version_observed']=next((line.split()[-1] for line in lines('guest-last.txt') if line.startswith('config.version ')),None)
report['addresses']=[l.split()[1] for l in lines('interfaces.txt') if l.strip().startswith('inet ')]
samples=json.loads(read('http-results.json'))
raw_body={}
separator=b'===== Additional requests (raw curl stdout, stderr in individual logs) =====\n'
combined=read('probes.txt').split(separator,1)[0]+separator
for name,path in [('http-root','/'),('https-root','/'),('https-check','/'),('https-ecdhe','/'),('http-index','/cgi-bin/index.cgi'),('http-css','/css/management.css'),('https-gcm','/')]:
    raw=read(name+'.raw')
    body=raw.partition(b'\r\n\r\n')[2]
    if name.endswith('-root'):
        code=samples[int(name.startswith('https'))]['curl_exit']
        err=lines(name+'.stderr')
    else:
        code=int(lines(name+'.cmd')[-1].split('=')[-1])
        err=lines(name+'.log')
        combined+=b'\n== '+name.encode()+b' ==\n'+read(name+'.cmd')+raw+b'\n'
    raw_body[name]=body
    result={'name':name,'request':'GET '+path,'curl_exit':code,'status':raw.split(b'\r\n',1)[0].decode('latin1') if raw else None,
            'raw_bytes':len(raw),'body_bytes':len(body),'body_sha256':sha(body) if body else None,
            'login_page':b'TrippLite Management Console' in body and b'name="login"' in body}
    result['curl_error']=next((l for l in err if l.startswith('curl: ')),None)
    result['tls']=next((l for l in err if 'SSL connection using' in l),None)
    report['probes'].append(result)
(o/'probes.txt').write_bytes(combined)
report['matching_login_bodies']=bool(raw_body['http-root']) and raw_body['http-root']==raw_body['http-index']==raw_body['https-gcm']
expected=(o/'css.sha256').read_text().split()[0]
report['css_matches_extracted_file']=sha(raw_body['http-css'])==expected
(o/'run.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
# The original console and guest streams remain unmodified.
patterns=['/dev failed','WARNING: device has no MAC','No flash config','Failed to open /var/run/serial-ports','Segmentation fault','No sensors found','invalid GPIO','/sys/bus/mdio_bus','cannot stat','cannot rename',"can\x27t initialize iptables","can\x27t initialize ip6tables",'syntax error near','done < <','unable to initialize table','Starting RPC','Running product specific','generating /etc/config/ssl_key','openssl.cnf','self-signed certificate has been updated','[B09-12] added','sh -n rc=','bash -n rc=','last marker:','config.version ']
excerpt=[]
for f in ['console.log','guest.log']:
    seen=set()
    for n,line in enumerate(lines(f),1):
        for pattern in patterns:
            if pattern in line and pattern not in seen:
                seen.add(pattern)
                excerpt.append(f'{f}:{n}  '+line)
                break
(o/'events.txt').write_text('\n'.join(excerpt)+'\n')
