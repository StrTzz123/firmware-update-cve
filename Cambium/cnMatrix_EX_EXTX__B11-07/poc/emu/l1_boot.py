#!/usr/bin/env python3
"""Level-1 full-system boot of the vendor initramfs (cnMatrix EX, ARM) with the harness armmp kernel.

Boots qemu-system-arm -M virt with the unmodified vendor cpio and drives the serial console.

usage: l1_boot.py --kernel K --initrd C --log console.log [--max 150]
                   [--script steps.json] [--append-extra "..."]

steps.json: [{"name": "...", "wait": "regex or null", "timeout": 60, "send": "text\\n", "capture": 8}, ...]
  - wait   : console regex that must appear before `send` (null = send immediately)
  - send   : text written to the serial console (use a trailing \\n for Enter)
  - capture: seconds to keep reading after `send`
Prints the serial log at the end and writes it to --log.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

BUF = bytearray()
LOCK = threading.Lock()
PROC = None


def reader():
    while True:
        chunk = PROC.stdout.read1(4096) if hasattr(PROC.stdout, "read1") else PROC.stdout.read(1)
        if not chunk:
            break
        with LOCK:
            BUF.extend(chunk)


def snapshot():
    with LOCK:
        return bytes(BUF)


def wait_for(pattern, timeout):
    t0 = time.time()
    seen = 0
    while time.time() - t0 < timeout:
        data = snapshot()
        if pattern is None:
            return len(data)
        m = re.search(pattern, data[seen:].decode("latin1"), re.S)
        if m:
            return seen + len(m.group(0).encode("latin1"))
        seen = max(0, len(data) - 4096)
        time.sleep(0.2)
    return None


def main():
    global PROC
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--initrd", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--max", type=float, default=150)
    ap.add_argument("--script", default="")
    ap.add_argument("--append-extra", default="")
    ap.add_argument("--memory", default="512")
    ap.add_argument("--cpu", default="cortex-a15")
    ap.add_argument("--rdinit", default="/sbin/init")
    a = ap.parse_args()

    cmd = ["qemu-system-arm", "-M", "virt", "-cpu", a.cpu, "-m", a.memory, "-smp", "1",
           "-kernel", a.kernel, "-initrd", a.initrd,
           "-append", "console=ttyAMA0 rdinit=%s %s" % (a.rdinit, a.append_extra),
           "-display", "none", "-monitor", "none", "-serial", "stdio", "-no-reboot"]
    print("$ " + " ".join(cmd), flush=True)
    t0 = time.time()
    PROC = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    steps = json.load(open(a.script)) if a.script else []
    results = []
    try:
        for st in steps:
            if time.time() - t0 > a.max:
                results.append({"step": st.get("name"), "error": "time budget exhausted"})
                break
            pos = wait_for(st.get("wait"), st.get("timeout", 60))
            if pos is None:
                results.append({"step": st.get("name"), "error": "timeout waiting for %r" % st.get("wait")})
                continue
            if st.get("send"):
                PROC.stdin.write(st["send"].encode("latin1"))
                PROC.stdin.flush()
            time.sleep(st.get("capture", 5))
            data = snapshot()
            results.append({"step": st.get("name"), "wait": st.get("wait"), "send": st.get("send"),
                            "output": data[pos:].decode("latin1", "replace")})
        rest = a.max - (time.time() - t0)
        if rest > 0:
            time.sleep(min(rest, a.max))
    finally:
        PROC.kill()
        PROC.wait()
    log = snapshot().decode("latin1", "replace")
    with open(a.log, "w") as f:
        f.write(log)
    print("qemu exit=%d after %.0fs, console bytes=%d" % (PROC.returncode, time.time() - t0, len(log)))
    for r in results:
        print("=== step %s ===" % r.get("step"))
        print(json.dumps({k: v for k, v in r.items() if k != "output"}, ensure_ascii=False))
        if "output" in r:
            print(r["output"][-3000:])
    print("=== last 3500 bytes of console ===")
    print(log[-3500:])


if __name__ == "__main__":
    main()
