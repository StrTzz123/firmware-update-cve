#!/usr/bin/env python3
"""Verify captured evidence directly against the extracted factory WebUI."""
import hashlib, json, sys, shutil
from pathlib import Path
out = Path(__file__).resolve().parent
root = Path(sys.argv[1])
web = (root/"WebUI/index.html").read_bytes()
def sha(b):
    return hashlib.sha256(b).hexdigest()
report = {"reference":"/WebUI/index.html","reference_length":len(web),"reference_sha256":sha(web),
          "auto":json.loads((out/"boot.json").read_bytes()),"runs":[]}
best = None
for name in ["base","confirm"]:
    d = out / name
    run = json.loads((d/"run.json").read_bytes())
    report["runs"].append(run)
    for p in run["probes"]:
        tag = p["tag"]
        raw = (d/(tag+".http")).read_bytes()
        headers, sep, body = raw.partition(b"\r\n\r\n")
        p["body_length"] = len(body)
        p["body_sha256"] = sha(body) if sep else None
        f = d/(tag+".time.txt")
        if f.is_file():
            p["guest_uptime_s"] = float(f.read_text().split()[0])
        p["exact_match"] = bool(p["curl_rc"]==0 and p["status"]=="HTTP/1.1 200 OK" and sep and web==body)
        if p["exact_match"] and (d/(tag+".netstat.txt")).exists():
            best = d,tag
if best:
    d, tag = best
    report["selected"] = d.name + "/" + tag
    for file in ["console.log","probes.txt","qemu.cmd","qemu.log","run.json"]:
        shutil.copyfile(d/file,out/file)
    for file in ["netstat.txt","interfaces.txt","host-ss.txt","ps.txt","tcp.txt","udp.txt","mounts.txt","modules.txt","route.txt","uname.txt","time.txt"]:
        src = d/(tag+"."+file)
        if src.exists():
            shutil.copyfile(src,out/file)
    shutil.copyfile(d/(tag+".http"),out/"GET_root.http")
(out/"verification.json").write_text(json.dumps(report,indent=2)+"\n")
print("Reference",len(web),sha(web))
for run in report["runs"]:
    for p in run["probes"]:
        print(run["variant"], p["tag"], p["status"] or p["error"], "exact match:",p["exact_match"])
if not best:
    sys.exit("No verified HTTP 200 with matching body and guest netstat")

