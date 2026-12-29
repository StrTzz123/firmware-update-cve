"""Only create an annotated diagnostic if the provided program stopped before JSON output."""
import json, os, pathlib, re
o=pathlib.Path(os.environ['O'])
path=o/'boot.json'
if not path.exists():
    txt=(o/'boot.log').read_text(errors='replace')
    summary={'source':'summarize.py from boot.log + boot.exit, not emu_boot_probe.py output',
             'tool_json_written':False,'exit_code':int((o/'boot.exit').read_text()),
             'outcome':None,'host_port':None,'readiness':None,'probes':[],
             'error':next((v for v in reversed(txt.splitlines()) if 'Error:' in v),txt[-500:]),
             'configured_forwards_only':re.findall(r'hostfwd=tcp:127[.]0[.]0[.]1:[0-9]+-[0-9.]+:[0-9]+',(o/'harness-qemu.cmd').read_text()) if (o/'harness-qemu.cmd').exists() else []}
    path.write_text(json.dumps(summary,indent=2)+'\n')
