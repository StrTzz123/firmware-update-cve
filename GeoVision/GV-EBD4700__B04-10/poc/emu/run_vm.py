#!/usr/bin/env python3
"""Boot the GeoVision GV-EBD4700 (B04-10) vendor userland in qemu-system-arm and run the lab PoC.

usage (from the report directory, after poc/unpack.py; needs the Debian 6.1.0-50-armmp module
       nandsim.ko from linux-image-6.1.0-50-armmp, see poc/README.md):
  python run_vm.py --rootfs _work/unp/rootfs --vendor-cpio _work/unp/vendor.cpio \
      --mods _work/mods --medium _work/medium_pos --out _work/run_pos [--timeout 420]

One VM at a time. The VM is terminated when "=== B04-10 LAB DONE" appears on the serial
console or after --timeout seconds. Logs in --out: qemu.cmd, console.log, run.json.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_vm  # noqa: E402

DONE = b"=== B04-10 LAB DONE"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--vendor-cpio", required=True)
    ap.add_argument("--mods", required=True)
    ap.add_argument("--medium", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--kernel", default=os.path.expanduser("~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"))
    ap.add_argument("--memory", default="768M")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cpio = out / "guest.cpio"
    build_vm.build(args.rootfs, args.vendor_cpio, args.mods, HERE / "lab", args.medium, cpio)
    console = out / "console.log"
    console.write_bytes(b"")
    qemu = ["qemu-system-arm", "-name", "B04-10-lab", "-M", "virt,highmem=off", "-cpu", "cortex-a15",
            "-accel", "tcg,thread=multi", "-smp", "2", "-m", args.memory, "-nodefaults", "-no-reboot",
            "-display", "none", "-monitor", "none", "-serial", "file:" + str(console.resolve()),
            "-kernel", args.kernel, "-initrd", str(cpio.resolve()),
            "-append", "console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=4",
            "-pidfile", str((out / "qemu.pid").resolve())]
    (out / "qemu.cmd").write_text(" ".join(qemu) + "\n")
    meta = {"qemu": " ".join(qemu), "medium": args.medium, "timeout_s": args.timeout}
    t0 = time.monotonic()
    stopped = "guest powered off"
    with open(out / "qemu.log", "wb") as log:
        p = subprocess.Popen(qemu, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            while p.poll() is None:
                if DONE in console.read_bytes():
                    try:
                        p.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        pass
                    break
                if time.monotonic() - t0 > args.timeout:
                    stopped = "timeout, VM terminated by the driver"
                    break
                time.sleep(0.5)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
    data = console.read_bytes()
    meta.update(exit=p.returncode, seconds=round(time.monotonic() - t0, 1), stopped=stopped,
                console_bytes=len(data), lab_done=DONE in data)
    (out / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps({k: v for k, v in meta.items() if k != "qemu"}))
    return 0 if meta["lab_done"] else 1


if __name__ == "__main__":
    sys.exit(main())
