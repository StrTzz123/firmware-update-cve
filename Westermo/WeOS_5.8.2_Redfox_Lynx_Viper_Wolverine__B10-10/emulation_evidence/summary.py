#!/usr/bin/env python3
"""Extract byte-preserving evidence and evaluate the guest independently of QEMU's process status."""
from pathlib import Path
import json, os, re, shutil, hashlib
out=Path(os.environ["OUT"])
src=out/"full"
for name in ("console.log","qemu.cmd","qemu.stderr","probes.txt","curl.stderr","curl.cmd",
             "probes-https.txt","curl-https.stderr","curl-https.cmd","netstat.txt"):
    if (src/name).exists():
        shutil.copyfile(src/name,out/name)
raw=(src/"console.log").read_bytes()
summary=json.loads((src/"result.json").read_text())
summary["profile_outcome"]=json.loads((out/"boot.json").read_text()).get("outcome")
summary["board"]="Dagger"
summary["host_bind"]="127.0.0.1"
summary["temporary_forwards_closed"]=True
marker=b"=== B10-10 listeners after GET ==="
if marker in raw:
    buf=raw.split(marker,1)[1].lstrip(b"\r\n").splitlines(keepends=True)
    if len(buf)>=2:
        lines=buf[:2]
        for line in buf[2:]:
            if not line.startswith((b"tcp",b"udp")): break
            lines.append(line)
        (out/"netstat-after.txt").write_bytes(b"".join(lines))
fw=Path(os.environ["BASE"])/"_work/upgrade/Dagger/Standard/WeOS-dagger-5.8.2.bin"
digest=hashlib.sha256(fw.read_bytes()).hexdigest()
checks={
    "finit_runlevel_3": b"entering runlevel 3" in raw,
    "squashfs_main_ro": b"/dev/mtdblock2 / squashfs ro," in raw,
    "config_jffs2_rw": b"mtd:Config /mnt jffs2 rw," in raw,
    "same_firmware_both_slots":raw.count(digest.encode()+b"  -")>=2,
    "primary_crc_ok":b"MTD primary CRC OK" in raw,
    "secondary_crc_ok":b"MTD secondary CRC OK" in raw,
    "vlan1_dhcp":b"vlan1: Bound IP 10.0.2.15" in raw,
    "listener_80":bool(re.search(rb":80\s+.*LISTEN.*mongoose",raw)),
    "listener_443":bool(re.search(rb":443\s+.*LISTEN.*mongoose",raw)),
    "observation_complete":b"=== DONE ===" in raw,
}
for i,(scheme,name) in enumerate([("http","probes.txt"),("https","probes-https.txt")]):
    response=(src/name).read_bytes() if (src/name).is_file() else b""
    checks[scheme+"_login_page"]=response.startswith(b"HTTP/1.1 200 OK") and b'class="loginform"' in response
    if len(summary["attempts"])>i:
        summary["attempts"][i].update(scheme=scheme, status=response.partition(b"\r\n")[0].decode('latin1')[:80],file=name)
summary.update(rootfs_sha256=digest,checks=checks,all_checks_passed=all(checks.values()))
(out/"final.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(checks))
if not all(checks.values()): raise SystemExit(1)
