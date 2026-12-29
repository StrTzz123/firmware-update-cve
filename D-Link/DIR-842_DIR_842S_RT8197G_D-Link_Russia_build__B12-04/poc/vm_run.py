#!/usr/bin/env python3
"""Boot the DIR-842S rootfs in the IotAgentQemu mipsel harness and run a guest script.

usage: vm_run.py <guest_script.sh> <out.txt> [timeout_s]
Run with cwd = _work/vm (relative work_dir keeps the QEMU unix sockets under 108 bytes).
"""
import sys, json, os
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from pathlib import Path
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipsel

REPORT = Path("/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/D-Link/DIR-842_DIR_842S_RT8197G_D-Link_Russia_build__B12-04")
rootfs = REPORT / "_work/emu/rootfs"
payload = REPORT / "_work/payload"
script = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
timeout = float(sys.argv[3]) if len(sys.argv) > 3 else 600.0
os.chdir(REPORT / "_work/vm")

files = {p.name: p for p in sorted(payload.iterdir()) if p.is_file()}
files["run.sh"] = script
lines = []
def say(*a):
    s = " ".join(str(x) for x in a)
    lines.append(s); print(s, flush=True)
vm = MicroVmSubstrate(kernel_path=resolve_kernel_mipsel(), arch="mipsel", bus_mode="cfm",
                      work_dir=Path("."), guest_ports=(80,), guest_ip="192.168.0.1",
                      ro_verifier_files=files, use_busd_mount=True)
spec = BootProfileSpec(firmware_id="B12-04", arch="mipsel", rootfs_path=str(rootfs), timeout_s=240.0)
try:
    info = vm.boot(spec, {})
    say("== qemu argv ==", " ".join(vm._qemu_command()))
    say("== boot ==", json.dumps(info, default=str))
    rc, o = vm.run_cmd("sh /ro_verifier/run.sh 2>&1", timeout=timeout)
    say("== guest rc ==", rc)
    say(o)
finally:
    vm.close()
    say("== closed ==")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
