"""Preserve native JSON when present, otherwise mark a reconstructed failure record explicitly."""
import json,re
from pathlib import Path
d=Path(__file__).resolve().parent
if not (d/'boot.json').exists():
 log=(d/'boot.log').read_text(errors='replace')
 try:
  obj=json.loads(log); obj['_source']='parsed probe stdout (boot.log)'
 except json.JSONDecodeError:
  cmd=(d/'harness_process.txt').read_text() if (d/'harness_process.txt').exists() else ''
  mapping=re.findall(r'hostfwd=tcp:127\.0\.0\.1:(\d+)-([\d.]+):(\d+)',cmd)
  obj={'_source':'postprocessed boot.log + harness_process.txt; probe raised before emitting JSON',
       'exit_code':int((d/'boot.exit').read_text()),'outcome':None,'host_port':None,'probes':[],
       'exception':log.strip().splitlines()[-1] if log.strip() else None,
       'configured_forwards_only':[dict(host_port=int(h),guest=ip,guest_port=int(p)) for h,ip,p in mapping]}
 (d/'boot.json').write_text(json.dumps(obj,indent=2)+'\n')
