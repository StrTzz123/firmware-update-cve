#!/usr/bin/env python3
"""Keep the supplied harness on loopback and tee its serial socket without consuming it."""
import os,sys,pathlib,shlex
out=pathlib.Path(os.environ["OUT"])
args=["/usr/bin/qemu-system-arm","-name","B10-22-harness"]
src=iter(sys.argv[1:])
for arg in src:
    if arg=="-netdev":
        spec=next(src)
        assert spec.startswith("user,") and "hostfwd=tcp:127.0.0.1:" in spec
        args.extend([arg,spec+",restrict=on"])
    elif arg=="-serial":
        spec=next(src)
        assert spec.startswith("unix:")
        path=spec.split(",")[0][5:]
        args.extend(["-chardev",f"socket,id=ser0,path={path},server=on,wait=off,logfile={out}/harness-console.log","-serial","chardev:ser0"])
    else: args.append(arg)
(out/"harness-qemu.txt").write_text(shlex.join(args)+"\n")
os.dup2(os.open(out/"harness-stderr.log", os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),2)
os.execv(args[0],args)

