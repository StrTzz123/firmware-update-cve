#!/usr/bin/env python3
"""Drop a list of steps (JSON on stdin) into the emulation daemon's cmd dir and wait for all results."""
import sys, json, time
from pathlib import Path
ctl = Path(sys.argv[1]); wait = float(sys.argv[2]) if len(sys.argv) > 2 else 240.0
steps = json.loads(sys.stdin.read())
tag = sys.argv[3] if len(sys.argv) > 3 else "b"
names = []
for i, st in enumerate(steps):
    n = "%s%03d" % (tag, i); names.append(n)
    (ctl / "cmd" / (n + ".json")).write_text(json.dumps(st))
t0 = time.time(); res = {}
while time.time() - t0 < wait:
    for n in names:
        if n in res: continue
        p = ctl / "out" / (n + ".json")
        if p.exists():
            try: res[n] = json.loads(p.read_text())
            except Exception: continue
            p.unlink()
    if len(res) == len(names): break
    time.sleep(0.3)
if len(sys.argv) > 4:
    Path(sys.argv[4]).write_text(json.dumps(res, ensure_ascii=False, indent=1))
for n in names:
    r = res.get(n)
    if r is None:
        print("== %s: NO RESULT" % n); continue
    print("== %s rc=%s err=%s" % (n, r.get("rc"), r.get("error")))
    if r.get("out") is not None:
        lines = [l for l in r["out"].splitlines() if l.strip() and not l.startswith("#")]
        print("   out:", " | ".join(lines)[: int(r["cmd"].get("max", 1800))])
    if "resp" in r:
        print("   try=%s bytes=%s attempts=%s" % (r.get("try_index"), r.get("bytes"), json.dumps(r.get("attempts"))[:300]))
        print("   resp:", repr(r.get("resp"))[: int(r["cmd"].get("max", 900))])
