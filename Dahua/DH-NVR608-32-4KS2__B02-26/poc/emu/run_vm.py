#!/usr/bin/env python3
"""Full-system QEMU driver for the B02-26 PoC.

Boots the vendor kernel + vendor RAM-disk rootfs (+ /labinit observer) on qemu-system-x86_64
(KVM if available), forwards 127.0.0.1:<port> -> guest 192.168.1.108:3800, waits until the
unmodified vendor `upgraded` daemon listens, then pushes the given packages through the
vendor upgrade protocol (poc_3800.Client) in the given order and records:
  <out>/console.log      guest ttyS0 (kernel + init + script output written to /dev/console)
  <out>/observer.log     guest ttyS1 (labinit observer + upgraded's own UPGRADED_MSG lines)
  <out>/session.log      host side transcript (protocol replies, timing)
  <out>/qemu.cmd, <out>/result.json

usage: run_vm.py --vm <vmdir from build_vm.sh> --out <outdir> --pkg stale=<bad.bin> --pkg forged=<poc.bin>
"""
import argparse
import json
import os
import select
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from poc_3800 import Client  # noqa: E402

GUEST_IP = "192.168.1.108"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def qemu_cmd(vm, out, port, accel):
    vm, out = str(vm), str(out)
    return ["qemu-system-x86_64", "-name", "B02-26-poc", "-machine", "q35",
            "-cpu", "host" if accel == "kvm" else "max", "-accel", accel, "-smp", "4", "-m", "3072",
            "-nodefaults", "-no-reboot", "-display", "none", "-monitor", "none",
            "-serial", "file:" + out + "/console.log", "-serial", "file:" + out + "/observer.log",
            "-pidfile", vm + "/vm.pid", "-kernel", vm + "/bzImage", "-initrd", vm + "/poc.gz",
            "-append", "console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 root=/dev/ram0 rw "
                       "ramdisk_size=327680 loglevel=7 panic=-1 init=/labinit",
            "-drive", "file=" + vm + "/dom.raw,format=raw,if=none,id=dom,snapshot=on",
            "-device", "ide-hd,drive=dom,bus=ide.0",
            "-device", "pcie-root-port,id=rp1,chassis=1,slot=3,addr=03.0",
            "-device", "pcie-root-port,id=rp2,chassis=2,slot=4,addr=04.0",
            "-netdev", f"user,id=lan,restrict=on,net=192.168.1.0/24,host=192.168.1.2,dhcpstart={GUEST_IP},"
                       f"hostfwd=tcp:127.0.0.1:{port}-{GUEST_IP}:3800",
            "-device", "igb,netdev=lan,mac=52:54:00:02:26:01,bus=rp1,addr=00.0,multifunction=on",
            "-netdev", "user,id=lan2,restrict=on,net=192.168.2.0/24",
            "-device", "igb,netdev=lan2,mac=52:54:00:02:26:02,bus=rp2,addr=00.0"]


def wait_marker(paths, marker, timeout, proc):
    t0 = time.time()
    while time.time() - t0 < timeout:
        for p in paths:
            if p.exists() and marker.encode() in p.read_bytes().replace(b"\r", b""):
                return p.name, time.time() - t0
        if proc.poll() is not None:
            return None, time.time() - t0
        time.sleep(0.5)
    return None, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vm", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pkg", action="append", default=[], help="label=path, sent in order")
    ap.add_argument("--accel", default="kvm")
    ap.add_argument("--boot-timeout", type=float, default=150)
    ap.add_argument("--after", type=float, default=240, help="seconds to watch after the last package")
    ap.add_argument("--neg-login", action="store_true",
                    help="first try a login with a wrong password on the same connection (control)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    port = free_port()
    cmd = qemu_cmd(a.vm, out, port, a.accel)
    (out / "qemu.cmd").write_text(shlex.join(cmd) + "\n")
    session = (out / "session.log").open("w")

    def log(msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        session.write(line + "\n")
        session.flush()
        print(line, flush=True)

    accel = "kvm" if (a.accel == "kvm" and os.access("/dev/kvm", os.W_OK)) else "tcg"
    if accel != a.accel:
        cmd = qemu_cmd(a.vm, out, port, accel)
    log(f"$ {shlex.join(cmd)}")
    qlog = (out / "qemu.log").open("wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
    res = {"port": port, "packages": [], "accel": accel}
    stop = {"flag": False}

    def on_sig(signum, frame):
        stop["flag"] = True

    for sg in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sg, on_sig)
    try:
        obs, con = out / "observer.log", out / "console.log"
        src, dt = wait_marker([obs], "POC_READY_3800", a.boot_timeout, proc)
        log(f"wait POC_READY_3800 -> {src} after {dt:.1f}s (qemu alive={proc.poll() is None})")
        if not src:
            res["error"] = "vendor upgraded did not come up"
        else:
            for spec in a.pkg:
                label, path = spec.split("=", 1)
                data = Path(path).read_bytes()
                log(f"--- package '{label}': {path} ({len(data)} bytes) ---")
                try:
                    # control (separate connection): a wrong password is refused by the same daemon
                    if a.neg_login:
                        n = Client("127.0.0.1", port, log)
                        n.login(b"dahua", b"wrong-password")
                        n.close()
                        time.sleep(3)
                    c = Client("127.0.0.1", port, log)
                    ok = c.login()
                    if ok:
                        ok = c.start(len(data))
                    if ok:
                        c.send_file(data)
                        c.end()
                        time.sleep(1)
                    c.close()
                except OSError as e:
                    log(f"protocol error: {e!r}")
                    ok = False
                res["packages"].append({"label": label, "path": path, "bytes": len(data), "sent": ok})
                # give the daemon time to log its verdict before the next package
                time.sleep(8 if label != a.pkg[-1].split("=")[0] else 1)
            src, dt = wait_marker([obs], "POC_DONE", a.after, proc)
            log(f"wait POC_DONE -> {src} after {dt:.1f}s (qemu alive={proc.poll() is None})")
            res["poc_done"] = bool(src)
            # the daemon reboots the device after a successful upgrade; -no-reboot ends QEMU
            t0 = time.time()
            while proc.poll() is None and time.time() - t0 < 60 and not stop["flag"]:
                time.sleep(1)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        res["qemu_exit"] = proc.returncode
        (out / "result.json").write_text(json.dumps(res, indent=2) + "\n")
        session.close()
        qlog.close()
    print(json.dumps(res))


if __name__ == "__main__":
    sys.exit(main())
