from pathlib import Path
import json, ast, hashlib
root = Path("out")
for f in root.glob("*.py"):
    ast.parse(f.read_text())
def read(n): return (root/n).read_bytes()
assert json.loads(read("boot.json")) == json.loads(read("boot.log"))
assert json.loads(read("boot.json"))["outcome"] == "BootFail"
assert b'No configuration available.' in read('probe-console.log')
assert b'No such file or directory' in read('native/console.log')
assert 'mips2' in read('layout.txt').decode()
for name in ["console.log","dmesg.log","observer.log","netstat.txt","sockets.txt","ifconfig.txt","probes.txt","curl.stderr","repeat-probes.txt","repeat-curl.stderr","run.json","qemu.txt"]:
    assert read(name) == read("verify/"+name) and len(read(name))>0, name
for dirname in ['native','vendor','verify','replay-URKQyzUY/verify']:
    data=json.loads(read(dirname+"/run.json"))
    assert data["remaining"]==[] and data["reason"]=="completed" and data["exit"]==0
    print(dirname,data["pid"],data["host_port"],data["elapsed"],"seconds")
    if dirname=='native':
        assert b'Connection reset by peer' in read(dirname+"/curl.stderr")
        continue
    assert b"Mounting file systems...Success!" in read(dirname+"/console.log")
    assert b"0.0.0.0:80 " in read(dirname+"/netstat.txt") and b"0.0.0.0:4416 " in read(dirname+"/netstat.txt")
    for i, probe in enumerate(data["curl"]):
        msg=read(dirname+"/"+("repeat-" if i else "")+"probes.txt")
        head,body=msg.split(b"\r\n\r\n",1)
        assert head.startswith(b"HTTP/1.1 401 Unauthorized") and b'Basic realm="Airlive"' in head
        assert b"lighttpd/1.4.31" in head and len(body)==333 and len(msg)==530
        print("GET /",len(msg),"bytes, 401, body SHA256",hashlib.sha256(body).hexdigest())
    if dirname!="vendor":
        assert len(data["curl"])==2
        assert b"END_OBSERVE" in read(dirname+"/observer.log")
for name in ["netstat.txt","ifconfig.txt","sockets.txt","dmesg.log"]:
    assert read(name) in read("observer.log")
print("Entry points, file integrity and raw log checks passed.")
