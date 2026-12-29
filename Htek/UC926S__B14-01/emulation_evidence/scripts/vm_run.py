#!/usr/bin/env python3
"""Boot the Htek UC926S (DSPG dvf99, ARM soft-float) rootfs in the IotAgentQemu armel harness,
run a guest setup script, send raw HTTP probes to the forwarded guest port 80, dump everything.

usage: vm_run.py <run.sh> <probes.json> <out.txt> [post.sh]
Run with cwd = _work/emu (relative work_dir keeps QEMU unix sockets under 108 bytes).
"""
import sys, json, os, time, socket
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from pathlib import Path
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec
from experiments.mvp_guardrailed_harness.env_paths import resolve_arm_virt_kernel

EMU = Path("/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC926S__B14-01/_work/emu")
rootfs = EMU.parent / "ubifs_out"
run_sh = Path(sys.argv[1]).resolve()
probes = json.load(open(sys.argv[2]))
out_path = Path(sys.argv[3]).resolve()
post_sh = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 else None
os.chdir(EMU)
lines = []
def say(*a):
    s = " ".join(str(x) for x in a)
    lines.append(s); print(s, flush=True)

def raw_http(port, method, path, headers=None, body=None, timeout=8.0):
    hdrs = {"Host": "192.168.0.1", "Connection": "close"}
    if headers: hdrs.update(headers)
    data = body.encode() if isinstance(body, str) else (body or b"")
    if body is not None and "Content-Length" not in hdrs:
        hdrs["Content-Length"] = str(len(data))
    req = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n"
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    s.sendall(req.encode() + data)
    chunks = []
    while True:
        try:
            b = s.recv(65536)
        except socket.timeout:
            chunks.append(b"<recv timeout>"); break
        if not b: break
        chunks.append(b)
    s.close()
    return b"".join(chunks)

files = {"run.sh": run_sh, "cssload.sh": EMU / "cssload.sh", "segv.so": EMU / "segv.so"}
if post_sh: files["post.sh"] = post_sh
vm = MicroVmSubstrate(kernel_path=resolve_arm_virt_kernel(), arch="armel", bus_mode="cfm",
                      work_dir=Path("/tmp/b1401emu"), guest_ports=(80,), guest_ip="192.168.0.1",
                      ro_verifier_files=files, use_busd_mount=True, memory_mb=512)
spec = BootProfileSpec(firmware_id="B14-01", arch="armel", rootfs_path=str(rootfs), timeout_s=240.0)
try:
    info = vm.boot(spec, {})
    say("== qemu argv ==", " ".join(vm._qemu_command()))
    say("== boot ==", json.dumps(info, default=str))
    say("== host_port ==", vm.host_port)
    rc, o = vm.run_cmd("sh /ro_verifier/run.sh 2>&1", timeout=150.0)
    say("== run.sh rc ==", rc); say(o)
    for p in probes:
        say(f"== probe {p.get('name','')}: {p['method']} {p['path']} (headers={p.get('headers')}, body_bytes={len(p.get('body') or '')})")
        try:
            resp = raw_http(vm.host_port, p["method"], p["path"], p.get("headers"), p.get("body"))
            say("   resp_bytes:", len(resp))
            say(resp[:1600].decode("latin1", "replace"))
        except Exception as e:
            say("   ERROR", f"{type(e).__name__}: {e}")
        time.sleep(0.5)
    if post_sh:
        rc, o = vm.run_cmd("sh /ro_verifier/post.sh 2>&1", timeout=90.0)
        say("== post.sh rc ==", rc); say(o)
finally:
    vm.close()
    say("== closed ==")
out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
