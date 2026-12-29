"""Extract complete raw sections without normalizing guest line endings."""
from pathlib import Path
import re, json, hashlib, sys, shutil
O=Path(__file__).resolve().parent
tag=sys.argv[1]
def get(name,ext='log'):
    return O/f'{name}.{tag}.{ext}'
for source,dest in [('console','console.log'),('guest','guest.log'),('probes','probes.txt'),('usernet','usernet.txt')]:
    file=get(source,dest.split('.')[-1])
    if file.exists(): shutil.copyfile(file,O/dest)
data=get('guest').read_bytes()
console=get('console').read_bytes()
def extract(a,b,file):
    entries=re.findall(b'=== '+a+b' ===\\r?\\n(.*?)=== '+b+b' ===',data,re.S)
    if entries:
        (O/file).write_bytes(entries[-1])
        return entries[-1]
    return b''
netstat=extract(b'netstat',b'processes','netstat.txt')
interfaces=extract(b'network',b'netstat','interfaces.txt')
processes=extract(b'processes',b'end','ps.txt')
logs=extract(b'logread',b'logend','logread.txt')
extract(b'system',b'logread','board-lan.txt')
snapshots=re.findall(rb'=== sample (\d+) ===\r?\n([0-9.]+) [^\n]*\n(.*?)=== end ===',data,re.S)
ports={g:int(h) for h,g in re.findall(r'127\.0\.0\.1\s+(\d+)\s+[0-9.]+\s+(80|443)\s+',get('usernet','txt').read_text())}
result={'tag':tag,'kernel':next((line.decode() for line in console.splitlines() if b'Linux version' in line),''),'init_complete':b'procd: - init complete -' in data,'host_ip':'127.0.0.1','host_port':ports.get('80'),'guest_port_to_host':ports,'sample_count':len(snapshots),'observed_uhttpd_uptime_s':[float(t) for n,t,s in snapshots if b'80 ' in s and b'/uhttpd' in s and b':80 ' in s], 'fwupdated_in_last_ps':b'/sbin/fwupdated' in processes,'probes':[]}
for name,scheme,endpoint in [('http','http','/'),('luci','http','/cgi-bin/luci'),('https','https','/'),('recheck','http','/')]:
    response=get(name,'raw')
    if not response.exists(): continue
    raw=response.read_bytes()
    head,_,body=raw.partition(b'\r\n\r\n')
    rec={'request':'GET '+endpoint,'scheme':scheme,'status':head.split(b'\r\n')[0][:100].decode('latin1'),'bytes':len(raw),'raw':response.name,'stderr':get(name,'stderr').read_text(),'body_sha256':hashlib.sha256(body).hexdigest()}
    if endpoint=='/': rec['matches_original_index']=body==Path('_work/rootfs/www/index.html').read_bytes()
    result['probes'].append(rec)
result['qemu_exited']='QEMU exit 0 pid' in get('run').read_text()
(O/'manual_boot.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
