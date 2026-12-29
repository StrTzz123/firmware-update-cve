"""Only read linked pages on this VM's loopback forwards. Keep curl output verbatim."""
from pathlib import Path
import subprocess as sp
import os, json, shlex, datetime
base = Path(os.environ["BASE"])
out = base / "out"
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")
def command(argv, name):
    r=sp.run(argv, capture_output=True, timeout=12)
    (out/name).write_bytes(r.stdout+r.stderr)
    return r
def listeners(ports, tag):
    expr = " or ".join("sport = :"+str(p) for p in ports.values())
    command(["ss","-lntp","(",""+expr,")"],tag+"-host-ss.txt")
    (out/(tag+"-ports.json")).write_text(json.dumps(ports,indent=2)+"\n")
def probe(tag,port,host,pages):
    dest=out/tag
    dest.mkdir(exist_ok=True)
    for n,path in enumerate(pages):
        url=f"http://127.0.0.1:{port}"+path
        cmd=["curl","-q","--noproxy","*","--connect-timeout","2","--max-time","5","--max-filesize","1048576","--http1.1","-i","--raw","-sS","-H","Host: "+host,"-H","Connection: close",url]
        when=now()
        p=sp.run(cmd,capture_output=True,timeout=10)
        name=f"{n:02d}"
        (dest/(name+".http")).write_bytes(p.stdout)
        (dest/(name+".stderr")).write_bytes(p.stderr)
        line=p.stdout.split(b"\r\n",1)[0][:100]
        with open(out/"probes.txt","ab") as f:
            f.write(f"\n===== {tag}/{name} {when} =====\n$ {shlex.join(cmd)}\n".encode())
            f.write(p.stdout)
            f.write(b"\n"+p.stderr+f"\n[curl rc={p.returncode}, stdout={len(p.stdout)} bytes]\n".encode())
        print(tag,path,p.returncode,line,len(p.stdout),flush=True)
def linked(ports,tag,guest,ip):
    probe(tag,ports[guest], ip if guest==80 else ip+":"+str(guest),["/","/html/top.html","/html/navi_gen.html","/cgi-bin/webconfig?page=status","/cgi-bin/webconfig?page=upgrade","/html/upgrade.html"])
