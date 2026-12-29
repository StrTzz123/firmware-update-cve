#!/usr/bin/env python3
"""Client for emu_lab.py's control socket.

usage: python3 -I emu_ctl.py <ctl.sock> '<json request>'
       python3 -I emu_ctl.py <ctl.sock> @file.json      (request read from a file)
"""
import json
import socket
import sys


def main():
    sock, req = sys.argv[1], sys.argv[2]
    if req.startswith("@"):
        req = open(req[1:], encoding="utf-8").read()
    c = socket.socket(socket.AF_UNIX)
    c.settimeout(300)
    c.connect(sock)
    c.sendall(req.encode("utf-8") + b"\n")
    data = b""
    while not data.endswith(b"\n"):
        chunk = c.recv(1 << 20)
        if not chunk:
            break
        data += chunk
    resp = json.loads(data.decode("utf-8", "replace"))
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for k, v in resp.items():
        if k in ("out", "body", "log"):
            print(f"--- {k} ---")
            print(v.replace("\r", ""))
        else:
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()
