#!/usr/bin/env python3
"""Extract the last complete guest netstat -lntup section from the second UART."""
import os, re, sys, shutil
from pathlib import Path
folder=Path(os.environ.get("OUT", Path(__file__).resolve().parent)).resolve()
source=Path(__file__).resolve().parent
if folder!=source and source not in folder.parents:
    sys.exit("Output must be inside out/")
stage=sys.argv[1]
if stage not in ("lan","ui"):
    sys.exit("Expected lan or ui")
snapshots=(folder/(stage+"-guest.log")).read_bytes()
tables=re.findall(rb"=== B14 end netstat ===\r*\n(Active Internet connections .*?\r*\n)(?= *sl +local_address)",snapshots,re.S)
if not tables:
    sys.exit("No complete PID netstat found in guest serial data")
(folder/(stage+"-netstat-pid.txt")).write_bytes(tables[-1])
if stage == "ui":
    for src,dst in (("console.log","console.log"),("probes.txt","probes.txt"),
                    ("netstat-pid.txt","netstat.txt"),("ss-host.txt","ss-host.txt")):
        p=folder/(stage+"-"+src)
        if p.is_file():
            shutil.copyfile(p,folder/dst)
    if (folder/"ui-login.raw").exists():
        import json
        meta=json.loads((folder/"ui-run.json").read_text())
        port=meta["host_ports"]["80"]
        request=("$ curl -q --noproxy '*' --http1.1 --raw --connect-timeout 3 --max-time 6 -isS "
                 "-H 'Host: 192.168.1.2' -H 'Connection: close' http://127.0.0.1:%d/login.asp\n"%port)
        with (folder/"probes.txt").open("ab") as f:
            f.write(request.encode()+(folder/"ui-login.raw").read_bytes()+b"\n")
            f.write((folder/"ui-login.err").read_bytes()+b"exit="+(folder/"ui-login.exit").read_bytes())
