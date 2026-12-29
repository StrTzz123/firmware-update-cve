"""Verify saved evidence without contacting a VM or any external service."""
import json, re
from pathlib import Path
from datetime import datetime as dt
out=Path(__file__).resolve().parent
def read(p):
    return p.read_bytes().replace(b"\r",b"").decode("utf-8",errors="replace")
probe=json.loads(read(out/"boot.json"))
assert (out/"boot.json").read_bytes()==(out/"boot.log").read_bytes()
assert probe["outcome"]=="NoWebDaemon" and probe["arch"]=="armhf"
assert read(out/"boot.exit").strip()=="1"
assert (out/"vendor.console.log").stat().st_size==0
assert "exit=124" in read(out/"vendor.status")
evidence={"sample_sha256":read(out/"sample.sha256").split()[0],
          "harness_outcome":probe["outcome"],"harness_host_port":probe.get("host_port"),
          "vendor":{"timeout_s":15,"serial_bytes":0,"exit":124},"runs":[]}
last=dt.fromisoformat(read(out/"vendor.status").strip().splitlines()[-1])
for mode in ("ram","disk"):
    d=out/mode
    meta=json.loads(read(d/"result.json"))
    assert meta["qemu_exit"]==0 and meta["serial_shell"] and meta["guest_ip_seen"]
    assert dt.fromisoformat(meta["start"])>=last
    last=dt.fromisoformat(meta["end"])
    log=read(d/"console.log")
    for name in ["netstat.txt","netstat-after.txt","network.txt","sockets.txt","mounts.txt",
                 "identity.txt","dmesg.log","modules.txt","ps.txt","ps-after.txt"]:
        tag=name.replace(".","_")
        raw=(d/"console.log").read_bytes()
        fragment=raw.split(("__BEGIN_"+tag+"__").encode(),1)[1].split(b"\n",1)[1].split(("__END_"+tag+"__").encode(),1)[0]
        assert fragment==(d/name).read_bytes(),name
    assert "Power down" in log
    assert "0.2.8\njetkvm-v2" in read(d/"identity.txt")
    assert "udhcpc: lease of 10.0.2.15 obtained" in log
    assert "chmod: /userdata/jetkvm/bin/jetkvm_app: No such file or directory" in log
    for f in ("netstat.txt","netstat-after.txt"):
        lines=read(d/f).strip().splitlines()
        assert len(lines)==2 and "Proto" in lines[1] and "Local Address" in lines[1]
    sock=read(d/"sockets.txt")
    assert sock.count("/proc/net/")==4 and sock.count("local_address")==4
    assert not re.search(r"^\s*\d+:",sock,re.M)
    mount="/userdata ext4 rw" in read(d/"mounts.txt")
    assert mount==(mode=="disk")
    if mount: assert "/dev/vdb / ext4 rw" in read(d/"mounts.txt")
    curl=read(d/"probes.txt")
    assert "127.0.0.1:"+str(meta["host_port"]) in curl and "> GET / HTTP/1.1" in curl
    assert "Connection reset by peer" in curl and "< HTTP/" not in curl and meta["curl_exit"]==56
    meta.update(userdata_mounted=mount,web_app_file_found=False,
                listening_tcp_udp=[],http_status=None,http_error="Connection reset by peer",
                network_client="udhcpc",guest_ipv4="10.0.2.15",failed_module_insertions=log.count("invalid module format"))
    evidence["runs"].append(meta)
for f in ("console.log","netstat.txt","probes.txt","dmesg.log","mounts.txt","network.txt"):
    assert (out/f).read_bytes()==(out/"disk"/f).read_bytes()
print(json.dumps(evidence,indent=2))
