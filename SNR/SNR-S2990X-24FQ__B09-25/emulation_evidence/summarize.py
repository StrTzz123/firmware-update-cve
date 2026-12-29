#!/usr/bin/env python3
"""Summarize serial, netstat and curl evidence. Separate guest sockets and QEMU forwards."""
import json, os, re
from pathlib import Path
logs=Path(os.environ.get("B09_LOGDIR",Path(__file__).resolve().parent))
result={}
for rev in ('R1','R2'):
    p=logs if rev=='R1' else logs/rev
    def read(name):
        return (p/name).read_text(errors='replace') if (p/name).exists() else ''
    main=json.loads(read('run.json'))
    console=read('console.log')
    original=json.loads(read('original/run.json'))
    system,net,http=map(read,['system.txt','netstat.txt','probes.txt'])
    times=re.findall(r'(?m)^(\d+\.\d+) \d+\.\d+$',net)
    result[rev]={
        'helper':json.loads(read('boot.json')),
        'helper_exit':int(read('boot.exit')),
        'vendor_zImage':{'serial_bytes':original['console_bytes'],'duration_s':original['wall_seconds']},
        'baseline':{'init':'Run /init as init process' in read('baseline/console.log'),'shell':'/ # ' in read('baseline/console.log')},
        'observed_vm':{key:main[key] for key in ('started','ended','pid','stop','returncode','wall_seconds')},
        'init_pid_1':bool(re.search(r'(?m)^ +1 +0 +init$',system)),
        'shell_prompt':'/ # ' in console,
        'mounts':sorted(set(re.findall(r'(?m)^\S+ on (/mnt/\w+ type \w+)',system))),
        'module_load_errors':re.findall(r"can't insert '([^']+)': invalid module format",console),
        'nos_pids':sorted(set(re.findall(r'(?m)^nos PID (\d+)',system))),
        'signals':re.findall(r'recv signal \d+, tid \d+',console),
        'states':re.findall(r'(?m)^State:\s+(.+)$',system),
        'do_sigtimedwait_samples':system.count('do_sigtimedwait'),
        'ifconfig_ipv4':sorted(set(re.findall(r'inet addr:([\d.]+)',system))),
        'guest_netstat_uptime_s':[float(t) for t in times],
        'guest_inet_listeners':re.findall(r'(?m)^(?:tcp6?|udp6?)\s+.*$',net) if times else None,
        'proc_net_socket_rows':len(re.findall(r'(?m)^\s*\d+: [0-9A-Fa-f]+:',net)) if times else None,
        'host_loopback_ports_by_guest_port':main['forward_guest_to_host'],
        'curl_exit':[main.get('curl_80_exit'),main.get('curl_443_exit')],
        'received_http_status_lines':re.findall(r'(?m)^< HTTP/.*$',http),
        'curl_errors':re.findall(r'(?m)^curl: .*$',http)}
print(json.dumps(result,ensure_ascii=False,indent=2))
