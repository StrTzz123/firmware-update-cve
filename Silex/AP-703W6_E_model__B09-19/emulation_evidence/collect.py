"""Copy raw log files and split the most recent complete guest netstat snapshot."""
import json,sys,shutil, re
from pathlib import Path
base=Path('out')
stage=base/sys.argv[1]
for name in ['console.log','guest.log','probes.txt','curl.stderr','curl.exit','host-ss.txt']:
    if (stage/name).exists():
        shutil.copyfile(stage/name,base/name)
raw=(stage/'guest.log').read_bytes() or (stage/'console.log').read_bytes()
snapshots=re.findall(rb'=== guest snapshot [0-9]+ ===.*?=== snapshot done ===\r?\n',raw,re.S)
if not snapshots: sys.exit('No complete snapshot')
last=snapshots[-1]
netstat=last.split(b'=== netstat begin ===',1)[1].split(b'\n',1)[1].split(b'=== netstat end ===',1)[0]
(base/'netstat.txt').write_bytes(netstat)
(base/'last-snapshot.log').write_bytes(last)
resp=(stage/'probes.txt').read_bytes()
status=resp.split(b'\r\n',1)[0].decode('latin1')
result={'stage':stage.name, 'machine':'virt', 'cpu':'cortex-a53', 'arch':'aarch64',
        'firmware_kernel_used':False,'userland':'sample.fw /init', 'host_port':int((stage/'host_port').read_text()),
        'guest_address':'10.0.2.15:80', 'bind':'127.0.0.1','http_method':'GET','path':'/',
        'http_status':status,'curl_exit':int((stage/'curl.exit').read_text()),'response_bytes':len(resp),
        'complete_snapshots':len(snapshots),'last_netstat_lines':netstat.decode('utf8','replace').splitlines(),
        'qemu_log':(stage/'run.log').read_text().splitlines()}
(base/'manual-boot.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=1))
