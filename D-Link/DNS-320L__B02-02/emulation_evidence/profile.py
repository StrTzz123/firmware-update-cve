"""Document a helper exception without attributing an outcome or response to the helper."""
import sys,json,os,re
from pathlib import Path
base=Path.home()/'lab_runs/B02-02'
out=base/'out'
sys.path.insert(0,str(Path.home()/'IotAgentQemu'))
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
root=base/'_work/rootfs'
profile=discover_firmware_profile(root,firmware_id=root.name)
d={'rootfs':str(root),'arch':profile.arch,'libc':list(profile.libc),'bus_mode':profile.bus_mode,
   'web_daemon':profile.web_daemon,'supported_by_substrate':profile.supported_by_substrate}
(out/'profile.json').write_text(json.dumps(d,indent=2)+'\n')
if not (out/'boot.json').exists():
    log=(out/'boot.log').read_text(errors='replace')
    argv=(out/'harness-argv.txt').read_text() if (out/'harness-argv.txt').exists() else ''
    d.update(source='Post-run summary from profile.py. No JSON returned by emu_boot_probe.py.',
        exit_code=int((out/'boot.exit').read_text()),outcome=None,host_port=None,probes=[],
        configured_host_to_guest=dict(re.findall(r"hostfwd=tcp:127[.]0[.]0[.]1:([0-9]+)-[0-9.]+:([0-9]+)",argv)),
        error=log.strip().splitlines()[-1] if log.strip() else None,
        log='boot.log',serial='harness-serial.log',manual_run='run.json')
    (out/'boot.json').write_text(json.dumps(d,indent=2)+'\n')
