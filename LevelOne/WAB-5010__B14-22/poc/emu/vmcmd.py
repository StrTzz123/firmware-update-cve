#!/usr/bin/env python3
"""vmcmd.py g <guest cmd> [timeout] | h <host(netns) cmd> [timeout] | <raw json>  -- vmc.py wrapper with JSON escaping"""
import json, subprocess, sys
RD = "/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/LevelOne/WAB-5010__B14-22"
if sys.argv[1] in ("g", "h"):
    req = {"op": "serial" if sys.argv[1] == "g" else "sh", "line" if sys.argv[1] == "g" else "cmd": sys.argv[2],
           "timeout": int(sys.argv[3]) if len(sys.argv) > 3 else 30}
else:
    req = json.loads(sys.argv[1])
p = subprocess.run(["python3", RD + "/poc/emu/vmc.py", RD + "/_work", json.dumps(req)], stdout=subprocess.PIPE)
sys.stdout.write(p.stdout.decode("utf-8").replace("\r", ""))
