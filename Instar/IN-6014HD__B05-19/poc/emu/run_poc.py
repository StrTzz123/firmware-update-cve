#!/usr/bin/env python3
"""Boot the B05-19 PoC initramfs once in qemu-system-arm (TCG, virt, no network) and keep the serial log.

usage: run_poc.py <workdir> <outdir>
  <workdir>/_work/rootfs.cpio.gz must exist (poc/emu/build.sh)
  writes <outdir>/console.log, <outdir>/qemu.stderr, <outdir>/results.json
"""
import json
import os
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

work, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
kernel = Path.home() / "datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
cmd = ["qemu-system-arm", "-name", "B05-19-poc", "-machine", "virt,highmem=off", "-cpu", "cortex-a15",
       "-accel", "tcg", "-m", "256", "-smp", "1", "-no-reboot", "-display", "none", "-monitor", "none",
       "-serial", "file:" + str(out / "console.log"), "-kernel", str(kernel),
       "-initrd", str(work / "_work/rootfs.cpio.gz"),
       "-append", "console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=4 labmode=poc"]
name = sys.argv[3] if len(sys.argv) > 3 else "run1"
res = {"name": name, "start": datetime.now(timezone.utc).isoformat(), "command": shlex.join(cmd)}
log = out / "console.log"
log.write_bytes(b"")
deadline_s = 300


def on_signal(signum, frame):
    raise SystemExit(128 + signum)


for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(s, on_signal)
t0 = time.monotonic()
with (out / "qemu.stderr").open("wb") as err:
    vm = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
    res["pid"] = vm.pid
    try:
        while vm.poll() is None:
            if "[lab] poc done" in log.read_bytes().decode("latin-1"):
                time.sleep(3)                      # let poweroff -f finish
            if time.monotonic() - t0 > deadline_s:
                res["timeout"] = True
                vm.terminate()
                try:
                    vm.wait(10)
                except subprocess.TimeoutExpired:
                    vm.kill()
                break
            time.sleep(1)
    finally:
        if vm.poll() is None:
            vm.kill()
res["end"] = datetime.now(timezone.utc).isoformat()
res["exit"] = vm.returncode
res["elapsed_s"] = round(time.monotonic() - t0, 1)
text = log.read_bytes().decode("latin-1")
res["poc_done"] = "[lab] poc done" in text
res["power_down"] = "Power down" in text or "reboot: System halted" in text
(out / "results.json").write_text(json.dumps(res, indent=2) + "\n")
print(json.dumps({k: v for k, v in res.items() if k != "command"}, indent=2))
