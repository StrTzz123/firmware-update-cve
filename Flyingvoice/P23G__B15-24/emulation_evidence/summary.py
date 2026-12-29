"""Summarise raw run data, keeping script completion and HTTP readiness independent."""
from pathlib import Path
import json, re, sys
o=Path(__file__).resolve().parent
modes=sys.argv[1:]
result={'probe_tool':json.loads((o/'boot.json').read_text()),'runs':[]}
for mode in modes:
    d=o/mode
    info=json.loads((d/'run.json').read_text())
    guest=(d/'guest.log').read_bytes()
    console=(d/'console.log').read_bytes()
    info['rcS_returned']=b'sysinit returned' in guest+console
    info['http_status_lines']=[x['result'] for x in info['probes'] if x['result'].startswith('HTTP/')]
    info['guest_endpoints'] = sorted(set(' '.join((v[0],v[3],v[-1])) for line in (d/'netstat.txt').read_text(errors='replace').splitlines()
        if len(v:=line.split())>=6 and v[0] in ('tcp','tcp6','udp','udp6')))
    info['version_mismatch']=b'version magic' in console
    info['nvram_error']=b'fv_nvram_init: No such device or address' in console
    info['device_error']=b'fv_devmanage_init: No such device or address' in console
    info['guest_times_s']=re.findall(r'=== snapshot ([0-9.]+)',guest.decode(errors='replace'))
    result['runs'].append(info)
(o/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
