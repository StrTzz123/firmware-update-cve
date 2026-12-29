"""Keep arm02 streams byte for byte and join sampled guest socket inodes with ix3000 descriptors."""
import json, re, shutil, socket
from pathlib import Path
from datetime import datetime
out=Path('out')
run=out/'arm02'
for f in ('console.log','netstat.txt','probes.txt'):
    shutil.copyfile(run/f,out/f)
net=(run/'netstat.txt').read_text()
console=(run/'console.log').read_bytes().decode('utf-8',errors='replace').split('\n')
terms=['Linux version ','Run /lab/init','temporary init','starting /usr/ix3000','hi_osal.ko','MAIN VERSION[','Sensor TYPE','SS_FLASH_Init: unable','load default parameters','Web interface(1)','/myapp/openssl: not found','SS_FLASH_WriteParam file /config/param/myparams success','SS_MTD_WriteLinuxKernel','open /dev/ai failed','open aenc dev fail','HI_MPI_AENC_GetStream err','get dhcp addr ok','UPnP: HTTP listening','Unable to sync time','Start WebServerProcess','webs: Listening','webs: onvif works','startRtspServer rtspPort','[lab] done','reboot: Power down']
with (out/'events.txt').open('w') as f:
    for i,line in enumerate(console,1):
        for term in terms.copy():
            if term in line:
                print(f'{i}: {line.rstrip()}',file=f)
                terms.remove(term)
scope='snapshot\tguest_uptime_s\tprotocol\tlocal_address\tlocal_port\tstate_hex\tinode\tix3000_pid\tfd'
rows=[]
for i,b in enumerate(net.split('[lab] snapshot ')[1:]):
    secs=b.splitlines()[0].split()[-1]
    pid=re.search(r'^\s*(\d+)\s+\S+\s+\./ix3000\s*$',b,re.M)
    fds={inode:fd for fd,inode in re.findall(r'(\d+) -> socket:\[(\d+)\]',b)}
    proto=None
    for line in b.splitlines():
        if line.startswith('ip -4 addr'): break
        if line.startswith('/proc/net/'):
            proto=line.split('/')[-1]
            continue
        if proto and re.match(r'^\s*\d+: ',line):
            fields=line.split()
            address,port=fields[1].split(':')
            raw=bytes.fromhex(address)
            ip=socket.inet_ntop(socket.AF_INET if len(raw)==4 else socket.AF_INET6,b''.join(raw[j:j+4][::-1] for j in range(0,len(raw),4)))
            ino=fields[9]
            if not (proto.startswith('tcp') and fields[3]=='0A' or proto.startswith('udp') and fields[3]=='07'): continue
            rows.append([i,secs,proto,ip,int(port,16),fields[3],ino,pid[1] if pid and ino in fds else '-',fds.get(ino,'-')])
with (out/'ports.tsv').open('w') as f:
    print(scope,file=f)
    for row in rows: print(*row,sep='\t',file=f)
info=json.loads((run/'status.json').read_text())
data={'tool_outcome':json.loads((out/'boot.json').read_text())['outcome'],'vendor_status':(out/'vendor/status').read_text().splitlines(),
      'vm':info['name'],'kernel':'6.1.0-50-armmp','original_program':'/usr/ix3000','guest':info['guest'],'host':'127.0.0.1','host_port':info['host_port'],
      'start_utc':info['start'],'finish_utc':info['finish'],'qemu_exit':info['qemu_exit'],'original_hardware_boot_verified':False,
      'authenticated_ui_tested':False,'upgrade_tested':False,'probes':[]}
for proto in ('tcp','udp'):
    data['ix3000_'+proto+'_sampled']=sorted({row[4] for row in rows if row[2]==proto and row[7]!='-'})
for i,a in enumerate(info['attempts'],1):
    content=(run/f'get{i}.stdout').read_bytes()
    assert len(content)==a['stdout_bytes']
    data['probes'].append(dict(id=i,seconds_from_start=round((datetime.fromisoformat(a['time'])-datetime.fromisoformat(info['start'])).total_seconds(),2),curl_exit=a['exit'],raw_bytes=len(content),status=content.split(b'\r\n',1)[0].decode('latin1') or None,digest_challenge=b'www-authenticate: digest ' in content.lower()))
data['http_responded']=any((a['status'] or '').startswith('HTTP/') for a in data['probes'])
(out/'result.json').write_text(json.dumps(data,indent=2)+'\n')
