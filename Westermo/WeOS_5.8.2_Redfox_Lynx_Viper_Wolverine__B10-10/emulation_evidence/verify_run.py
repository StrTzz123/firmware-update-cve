#!/usr/bin/env python3
"""Verify the records in out/ after all B10-10 processes have exited."""
from pathlib import Path
from datetime import datetime
import json,hashlib,subprocess
b=Path(__file__).resolve().parent.parent
out=b/"out"
sample=hashlib.sha256((b/"sample.fw").read_bytes()).hexdigest()
assert sample=="1f45db4d4328ad212dae31910bd1bef40412cdff157e5c30d0208175f3f87d04"
(out/"sample-after.sha256").write_text(sample+"  sample.fw\n")
assert not (b/"_work").exists()
print("checked sample SHA256 and absence of _work")
for stem in ("boot","boot-coronet"):
    assert (out/(stem+".log")).read_bytes()==(out/(stem+".json")).read_bytes()
for name in ("console.log","netstat.txt","probes.txt","probes-https.txt","curl.stderr","curl-https.stderr","qemu.cmd","qemu.stderr"):
    assert (out/name).read_bytes()==(out/"full"/name).read_bytes()
raw=(out/"console.log").read_bytes()
for name in ("netstat.txt","netstat-after.txt"):
    data=(out/name).read_bytes()
    assert data in raw and b"/mongoose" in data
print("raw copies, listener snapshots and tool JSON verified")
records=[]
for f in out.rglob("result.json"):
    r=json.loads(f.read_text())
    records.append((r["start"],r["finish"],r["pid"],f.parent.relative_to(out),r["exit"]))
records.sort()
previous=None
for start,end,pid,directory,code in records:
    print(start,end,"pid",pid,"exit",code,directory)
    assert previous is None or datetime.fromisoformat(start)>=previous
    previous=datetime.fromisoformat(end)
print("Recorded QEMU lifetimes were sequential")
result=subprocess.run(["pgrep","-a","qemu-system"],capture_output=True,text=True)
assert result.returncode in (0,1)
ours=[l for l in result.stdout.splitlines() if str(b)+"/" in l or "-name B10-10-" in l]
(out/"qemu-after.txt").write_text("".join(line+"\n" for line in ours))
print("pgrep -a qemu-system (filtered to this directory or -name B10-10-*):",len(ours),"remaining")
assert not ours
ok=[]
for f in sorted(out.rglob("final.json")):
    j=json.loads(f.read_text())
    if j["all_checks_passed"]:
        assert all(j["checks"].values()) and all(a["curl_rc"]==0 and a["status"]=="HTTP/1.1 200 OK" for a in j["attempts"])
        ok.append(str(f.parent.relative_to(out)))
print("All guest, CRC, DHCP and Web checks passed in",ok)
assert "." in ok and len(ok)>=2
