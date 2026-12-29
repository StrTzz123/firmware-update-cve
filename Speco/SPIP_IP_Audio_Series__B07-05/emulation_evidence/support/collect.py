#!/usr/bin/env python3
"""Derive small, verifiable summaries. Keep QEMU serial logs and curl bytes unchanged."""
import os, json, hashlib, re
from pathlib import Path
root = Path(os.environ["WORK"])/"rootfs"
out = Path(os.environ["OUT"])
digest = lambda b: hashlib.sha256(b).hexdigest()
def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
index = (root/"web/www/index.html").read_bytes()
files = ["bin/spk", "bin/fwupgrade", "etc/rc.local", "web/www/index.html"]
with (out/"app.sha256").open("w") as f:
    for p in files:
        f.write(digest((root/p).read_bytes())+"  "+p+"\n")
summary = {"tool":json.loads((out/"boot.json").read_text()),"runs":{}}
for mode in ["control","vendor","storage","ui-only"]:
    folder = out if mode=="vendor" else out/mode
    info = json.loads((folder/"result.json").read_text())
    assert info["mode"]==mode and info["power_down"] and info["qemu_exit"]==0
    assert info["probe_window"] and info["late_snapshot"]
    serial = (folder/"console.log").read_bytes()
    sockets = (folder/"netstat.txt").read_bytes()
    assert sockets.count(b"Active Internet connections")==3 and b"invalid option" not in sockets
    assert digest((root/"bin/spk").read_bytes()).encode() in serial
    assert all(("pid="+str(info["pid"])+",").encode() in line for line in
               (folder/"host-ss.txt").read_bytes().splitlines() if b"LISTEN" in line)
    assert (folder/"host-ss.txt").read_bytes().count(b"LISTEN")==2
    info["guest_netstat_ip_rows"] = sorted(set(x.decode().strip() for x in
                                             sockets.splitlines() if x.startswith((b"tcp", b"udp"))))
    info["guest_unix_rows"] = sorted(set(x.decode().strip() for x in
                                          sockets.splitlines() if x.startswith(b"unix")))
    for scheme in ["http","https"]:
        raw=(folder/(scheme+".raw")).read_bytes()
        info[scheme+"_bytes_with_headers"]=len(raw)
        if raw.startswith(b"HTTP/"):
            info[scheme+"_status_line"]=raw.splitlines()[0].decode("latin1")
    if mode in ["vendor","storage"]:
        trace=re.search(rb'== LAB spk syscalls /tmp/startup\.\d+ ==\r?\n(.*?)== LAB spk syscalls end ==', serial, re.S)
        assert trace
        (folder/"spk.strace").write_bytes(trace[1])
        info["flash_failure_reported"]=b"FLASH check failed!" in serial
        info["spk_bind_or_listen_observed"]=bool(re.search(rb"^(bind|listen)\(",trace[1],re.M))
        info["spk_flash_access"]=[line.decode(errors="replace") for line in trace[1].splitlines()
            if b"/dev/flash0" in line or (line.startswith(b"ioctl(") and b"ENOTTY" in line)]
        if mode=="storage":
            info["same_disk_sha256"]=(folder/"storage-before.sha256").read_text()==(folder/"storage-after.sha256").read_text()
    if mode=="ui-only":
        body=(folder/"http.raw").read_bytes().partition(b"\r\n\r\n")[2]
        info["index_comparison"]={"source":"web/www/index.html","index_sha256":digest(index),
                                  "http_body_sha256":digest(body),"body_bytes":len(body),"identical":body==index}
        save(folder/"comparison.json",info["index_comparison"])
    summary["runs"][mode]=info
save(out/"summary.json",summary)
print("Collected all four runs and verified serial, guest socket samples, host listeners and QEMU shutdown.")
