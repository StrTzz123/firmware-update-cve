#!/usr/bin/env python3
from pathlib import Path
from hashlib import sha256
import subprocess
import sys
out=Path('out')
if 'layout' in sys.argv:
    with (out/'verification.txt').open('w') as log:
        for name in ['sbin/init.sysvinit','bin/busybox','usr/local/bin/Challenge','usr/local/bin/upgraded','usr/local/bin/ClusterDCS','mnt/web/index.htm']:
            raw=subprocess.check_output(['debugfs','-R','cat /'+name,'_work/rootfs.img'],stderr=subprocess.DEVNULL)
            target=Path('_work/rootfs')/name
            assert target.is_file() and raw==target.read_bytes()
            print(sha256(raw).hexdigest(),len(raw),name,'OK (ext2 vs rdump)',file=log)
    with (out/'startup.txt').open('w') as dest:
        for name in ['etc/inittab','etc/init.d/rcS','etc/autorun_nvr.conf','etc/init.d/sonia','usr/local/bin/sonia_dog.sh','etc/init.d/upgrade-server','etc/display.conf','etc/sys_debug.conf']:
            print('\n==== /'+name+' ====',file=dest)
            print((Path('_work/rootfs')/name).read_text(errors='replace'),file=dest)
    with (out/'environment.txt').open('w') as dest:
        for cmd in (['uname','-m'],['qemu-system-x86_64','--version'],['python','--version'],['debugfs','-V'],['curl','--version'],['file','-v'],['readelf','--version']):
            print('$',' '.join(cmd),file=dest,flush=True)
            subprocess.run(cmd,stdout=dest,stderr=subprocess.STDOUT,check=True)
    sys.exit(0)

import json, re, shutil
def copy_to_top(tag,name,dest=None):
    if (out/tag/name).is_file():
        shutil.copyfile(out/tag/name,out/(dest or name))
tags=['baseline','stock','pcie','factory','observe','display','graphics','fallback','efi','control']
records={}
with (out/'all-probes.txt').open('wb') as probes, (out/'all-netstat.txt').open('wb') as sockets:
    for tag in tags:
        folder=out/tag
        if not (folder/'vm.json').exists(): continue
        data=json.loads((folder/'vm.json').read_text())
        assert 'end' in data
        records[tag]=data
        raw=(folder/'console.log').read_bytes() if (folder/'console.log').exists() else b''
        data.update(root_mounted=b'VFS: Mounted root' in raw,runlevel3=b'Entering runlevel: 3' in raw,login=b'Storage login:' in raw,app_banner_count=raw.count(b'Application Version Info:'))
        for name,key in [('probes.txt','curl'),('diagnostics.log','guest_netstat')]:
            data[key]=[]
            if not (folder/name).exists(): continue
            buf=(folder/name).read_bytes()
            header=('\n----- '+tag+' -----\n').encode()
            if key=='curl':
                probes.write(header+buf)
                for m in re.finditer(rb'(?m)^(\S+) \$ curl [^\n]+ (https?://127\.0\.0\.1:\d+/)\n.*?\[curl exit=(\d+) stdout=(\d+) bytes\]',buf,re.S):
                    data[key].append(dict(utc=m[1].decode(),url=m[2].decode(),exit=int(m[3]),bytes=int(m[4])))
            elif buf:
                idx=buf.find(b'=== optional isolated service start')
                with (folder/'netstat.txt').open('wb') as sub:
                    sockets.write(header)
                    for m in re.finditer(rb'=== snapshot ===\r?\n([0-9.]+) [^\n]*\n=== netstat -lntup ===\r?\n(.*?)=== end netstat ===\r?\n',buf,re.S):
                        sub.write(m[0])
                        sockets.write(m[0])
                        lines=[x.decode(errors='replace') for x in m[2].splitlines() if x.startswith((b'tcp',b'udp'))]
                        data[key].append(dict(uptime_s=float(m[1]),after_manual_upgrade_server=idx>=0 and m.start()>idx,lines=lines))
(out/'runs.json').write_text(json.dumps(records,indent=2,ensure_ascii=False)+'\n')
for tag in records:
    r=records[tag]
    print(tag,r['pid'],r['start'],r['end'],'runlevel3',r['runlevel3'],'login',r['login'],'snapshots',len(r['guest_netstat']),'curl',[(x['exit'],x['bytes']) for x in r['curl']])
copy_to_top('factory','console.log')
copy_to_top('factory','probes.txt')
copy_to_top('factory','host-ss.txt')
copy_to_top('observe','netstat.txt')
copy_to_top('observe','diagnostics.log')
copy_to_top('observe','console.log','console-application.log')

