#!/usr/bin/env python3
"""Cross-check raw HTTP entities, the startup marker, and guest socket ownership."""
from pathlib import Path
from hashlib import sha256
import json, os, re
base=Path(os.environ["O"])
web=Path(os.environ["R"])/"www"
def read(p):
    return p.read_bytes() if p.exists() else b""
result={}
def as_text(p):
    return read(p).decode("utf-8","replace").replace("\r","")
for name in [".","board","full"]:
    d=base/name
    rec={}
    result[name]=rec
    serial=as_text(d/"observer.log")
    runlog=as_text(d/"run.log")
    marker=re.search(r"rcS reached the final observer hook at uptime:\n([0-9.]+)",serial)
    rec["S99_marker_uptime_s"]=float(marker[1]) if marker else None
    rec["vm_reaped"]=bool(re.search(r"QEMU reaped \d+ exit 0",runlog))
    rec["observer_done"]="@@OBS_DONE" in serial
    rec["forward_closed"]=("LISTEN" in as_text(d/"host-ss.txt") and (d/"host-ss-after.txt").is_file() and "LISTEN" not in as_text(d/"host-ss-after.txt"))
    for url,fn in (("index.html","index.body"), ("js/config.js","config-js.body")):
        data=read(d/fn)
        rec[url]={"body_bytes":len(data),"sha256":sha256(data).hexdigest(),"byte_match":bool(data) and data==(web/url).read_bytes()}
    for fn in ("probes.txt","desktop-page.http"):
        if not (d/fn).exists(): continue
        head,sep,body=(re.split(rb"(\r?\n\r?\n)",read(d/fn),maxsplit=1)+[b"",b""])[:3]
        rec[fn]={"status":head.split(b"\r\n")[0].decode("latin1"),"body_bytes":len(body)}
        if fn=="probes.txt":
            rec[fn]["byte_match"]=bool(sep) and body==(web/"index.html").read_bytes()
        elif (web/"login.html").is_file():
            import difflib
            template=(web/"login.html").read_bytes()
            rec[fn]["matches_login_html"]=bool(sep) and body==template
            diff=difflib.unified_diff(template.decode(errors="replace").splitlines(True),body.decode(errors="replace").splitlines(True),fromfile="/www/login.html",tofile="desktop-page.http (body)",n=0)
            (d/"login.diff").write_text("".join(diff))
    rec["netstat_late"]=[line.split()[-1]+" "+line.split()[0]+"/"+line.split()[3].rsplit(":",1)[1]
        for line in as_text(d/"netstat-late.txt").splitlines() if line.startswith(("tcp","udp"))]
    for table,fds in (("tcp6","web-sockets"),("late-tcp6","late-sockets")):
        if not (d/(table+".txt")).is_file(): continue
        by_inode={}
        pid=None
        for line in as_text(d/(fds+".txt")).splitlines():
            if line.startswith("PID "): pid=line
            m=re.search(r"socket:\[(\d+)\]",line)
            if m: by_inode[m[1]]=pid
        entries=[]
        for line in as_text(d/(table+".txt")).splitlines()[1:]:
            f=line.split()
            if len(f)>=10 and f[3]=="0A":
                entries.append({"port":int(f[1].split(":")[-1],16),"inode":f[9],"owner":by_inode.get(f[9])})
        rec[table]=entries
print(json.dumps(result,ensure_ascii=False,indent=2))
