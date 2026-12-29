"""Index recorded evidence. No changes to the raw logs."""
import json,re,sys
from pathlib import Path
O=Path(sys.argv[1])
result={}
for d in sorted(O.iterdir()):
    if not d.is_dir() or not (d/'vm.log').exists():continue
    log=(d/'vm.log').read_text()
    events=log.splitlines()
    pid=re.search(r'^PID (\d+)',log,re.M)
    console=(d/'console.log').read_bytes().decode('latin1')
    obs=(d/'observe.log').read_bytes().decode('latin1')
    probes=(d/'probes.txt').read_bytes().decode('latin1')
    sockets=set()
    for ln in obs.splitlines()+console.splitlines():
        fields=ln.split()
        if len(fields)>5 and fields[0] in ('tcp','udp','tcp6','udp6') and fields[1].isdigit():
            sockets.add(' '.join([fields[0],fields[3],fields[-1]]))
    result[d.name]={
      'started':events[0].split(' ')[0],'stopped':events[-1].split(' ')[0],
      'qemu_pid':int(pid[1]) if pid else None,
      'forward_host_to_guest':dict(re.findall(r'hostfwd=tcp:127\.0\.0\.1:(\d+)-192\.168\.0\.1:(\d+)',log)),
      'guest_snapshot_uptime_s':[float(t) for t in re.findall('===== BEGIN ([0-9.]+) ',obs)],
      'observed_bindings':sorted(sockets),
      'sampled_processes':sorted(set(re.findall(r' /sbin/(httpd\.elf|rg-upgrade|upgrade_mgmt|rg-snmpd|rg-telnetd|dm_app|redis-server|ham|ssa_process|cli-server)(?=\s)',obs))),
      'guest_reset':'sysrq: Resetting' in console,
      'host_stop':'stopping own guest' in log,
      'http_status_lines':re.findall(r'^< (HTTP/[^\r\n]+)',probes,re.M),
      'curl_exit_codes':[int(code) for code in re.findall('^# curl exit (\\d+)',probes,re.M)],
      'curl_output_bytes':{f.name:f.stat().st_size for f in sorted(d.glob('*.raw'))},
    }
(O/'runs.json').write_text(json.dumps(result,indent=2)+'\n')

