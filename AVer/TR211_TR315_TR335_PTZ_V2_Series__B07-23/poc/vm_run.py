#!/usr/bin/env python3
"""B07-23: boot the lab initramfs in qemu-system-aarch64 (virt, TCG) and capture the serial console.

usage: vm_run.py <_work dir> <run dir> <timeout seconds> [extra -append words]
Only QEMU instances started by this script are terminated (pid file in <run dir>).
"""
import os, shlex, signal, subprocess, sys, time

W, RUN, TIMEOUT = sys.argv[1], sys.argv[2], int(sys.argv[3])
extra = sys.argv[4] if len(sys.argv) > 4 else ""
os.makedirs(RUN, exist_ok=True)
log = os.path.join(RUN, "console.log")
errf = os.path.join(RUN, "qemu-stderr.log")
cmd = ["qemu-system-aarch64", "-name", "B07-23-aver-virt", "-machine", "virt", "-cpu", "cortex-a57",
       "-accel", "tcg", "-smp", "2", "-m", "2048",
       "-kernel", os.path.join(W, "Image"), "-initrd", os.path.join(W, "lab.cpio.gz"),
       "-append", "console=ttyAMA0,115200 rdinit=/lab/init panic=-1 loglevel=4 " + extra,
       "-display", "none", "-monitor", "none",
       "-serial", "file:" + log, "-serial", "null", "-serial", "null",
       "-no-reboot", "-pidfile", os.path.join(RUN, "qemu.pid")]
open(os.path.join(RUN, "qemu.cmd"), "w").write(shlex.join(cmd) + "\n")
print(time.strftime("%H:%M:%S"), "launch:", shlex.join(cmd), flush=True)
t0 = time.time()
p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=open(errf, "wb"), stderr=subprocess.STDOUT)
seen = set()
MARK = ["LAB B07-23 start", "ttyAMA", "LAB step 1", "LAB step 2", "7za enabled", "copy standalone",
        "md5 ", "LAB step 3", "LAB result", "LAB B07-23 end", "Kernel panic", "isp error", "isp done"]
try:
    while True:
        rc = p.poll()
        try:
            txt = open(log, encoding="utf-8", errors="replace").read()
        except FileNotFoundError:
            txt = ""
        for m in MARK:
            if m in txt and m not in seen:
                seen.add(m)
                print(time.strftime("%H:%M:%S"), "marker: %r" % m, flush=True)
        if "LAB B07-23 end" in txt:
            # give the guest a moment for poweroff
            try:
                p.wait(90)
            except subprocess.TimeoutExpired:
                pass
            break
        if rc is not None:
            break
        if time.time() - t0 > TIMEOUT:
            print(time.strftime("%H:%M:%S"), "timeout -> terminating qemu pid", p.pid, flush=True)
            p.terminate()
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
            break
        time.sleep(2)
finally:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()
    open(os.path.join(RUN, "qemu.status"), "w").write("exit=%s elapsed=%.0fs\n" % (p.returncode, time.time() - t0))
print(time.strftime("%H:%M:%S"), "qemu exit=%s elapsed=%.0fs console bytes=%d" % (p.returncode, time.time() - t0, os.path.getsize(log) if os.path.exists(log) else -1), flush=True)
