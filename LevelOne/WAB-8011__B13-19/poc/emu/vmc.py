#!/usr/bin/env python3
"""vmc.py <work_dir> '<json request>' -- client for vmd.py (see vmd.py for the request format).

Prints the raw output of the guest command / host command followed by "[rc=N]"; for other ops prints JSON.
"""
import json
import socket
import sys

W, req = sys.argv[1], sys.argv[2]
try:
    timeout = json.loads(req).get("timeout", 60) + 15
except Exception:  # noqa: BLE001
    timeout = 75
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(timeout)
s.connect(W.rstrip("/") + "/ctl.sock")
s.sendall((req.strip() + "\n").encode("utf-8"))
buf = b""
while not buf.endswith(b"\n"):
    c = s.recv(1 << 16)
    if not c:
        break
    buf += c
r = json.loads(buf.decode("utf-8"))
if "output" in r or "stdout" in r:
    sys.stdout.write(r.get("stdout", "") + r.get("output", ""))
    sys.stdout.flush()
    if r.get("stderr"):
        sys.stderr.write("[stderr] " + r["stderr"])
    print("\n[rc=%s]" % r.get("rc"), "" if r.get("ok", True) else r)
else:
    print(json.dumps(r, ensure_ascii=False, indent=1))
