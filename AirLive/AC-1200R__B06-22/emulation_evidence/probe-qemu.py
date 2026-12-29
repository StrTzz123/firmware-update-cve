#!/usr/bin/env python3
"""Keep the harness's own socket and ports. Restrict SLIRP traffic and log the first serial port."""
from pathlib import Path
import os, sys, shlex
base = Path(os.environ["BASE"])
results = Path(os.getenv("B06_RESULTS",base/"out"))
args = ["/usr/bin/qemu-system-mipsel", "-name", "B06-22-probe"] + sys.argv[1:]
i = args.index("-nic")+1
assert args[i].startswith("user,")
args[i] += ",restrict=on,ipv6=off"
i = args.index("-serial")
sock = args[i+1].split(",")[0]
assert sock.startswith("unix:"+str(base/"_work")+"/")
args[i:i+2] = ["-chardev", f"socket,id=term0,path={sock[5:]},server=on,wait=off,logfile={results}/probe-console.log", "-serial", "chardev:term0"]
(results/"probe-qemu.txt").write_text(shlex.join(args)+"\n")
(base/"_work/probe.pid").write_text(str(os.getpid()))
os.execv(args[0],args)
