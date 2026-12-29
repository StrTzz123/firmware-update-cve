#!/usr/bin/env python3
"""Boot the B05-06 test disk once in an isolated QEMU process and save the evidence.

usage: run_vm.py <boot1|boot2> <workdir> <outdir>

The vendor bzImage (with its built-in initramfs) is booted directly, GRUB is skipped. The network
is slirp with restrict=on (no guest-initiated traffic, nothing reachable from outside the host)
and the guest TCP port 80 is forwarded to an ephemeral 127.0.0.1 port only. After the lab driver
prints its "done" marker (or after 240 s) the VM is sent SIGTERM and waited for.
"""
import datetime
import os
import shlex
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path

label = sys.argv[1]
assert label in ("boot1", "boot2")
work = Path(sys.argv[2])
out = Path(sys.argv[3]) / label
out.mkdir(parents=True, exist_ok=False)
done = ("<<<B05-06-LAB %s done>>>" % label).encode()


def note(*items):
    print(datetime.datetime.now().astimezone().isoformat(timespec="seconds"), *items, flush=True)


def stop(sig, frame):
    raise SystemExit(128 + sig)


for s in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(s, stop)


def pick():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


port = pick()


def ss(phase):
    with (out / ("ss-%s.txt" % phase)).open("wb") as f:
        sp.run(["ss", "-lntp", "( sport = :%d )" % port], stdout=f, stderr=sp.STDOUT)


cmd = ["qemu-system-x86_64", "-name", "B05-06-" + label, "-machine", "q35", "-accel", "kvm",
       "-cpu", "host", "-smp", "2", "-m", "2048", "-no-user-config", "-nodefaults", "-no-reboot",
       "-display", "none", "-monitor", "none", "-serial", "stdio",
       "-smbios", "type=2,manufacturer=Lab,product=PearlMini",
       "-kernel", str(work / "fw/linux"),
       "-append", "console=ttyS0,115200 loglevel=7 BOOTDEV=/dev/sda1 ROOTDEV=/dev/sda2 panic=5",
       "-drive", "if=none,id=disk0,file=%s,format=raw" % (work / "sata.raw"),
       "-device", "ide-hd,bus=ide.0,drive=disk0",
       "-device", "pcie-root-port,bus=pcie.0,id=rp1,addr=13.0,multifunction=on,chassis=1,slot=1",
       "-device", "pcie-root-port,bus=pcie.0,id=rp2,addr=13.1,chassis=2,slot=2",
       "-device", "pcie-root-port,bus=pcie.0,id=rp3,addr=13.3,chassis=3,slot=3",
       "-netdev", "user,id=isolated,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80" % port,
       "-device", "igb,bus=rp3,addr=0.0,netdev=isolated,mac=52:54:00:05:06:01,romfile="]
(out / "qemu.argv").write_text(shlex.join(cmd).replace(str(Path.home()), "~") + "\n")
(out / "ports.txt").write_text("127.0.0.1:%d -> 10.0.2.15:80\n" % port)
(out / "qemu.version").write_text(sp.run(["qemu-system-x86_64", "--version"],
                                        capture_output=True, text=True).stdout)
serial = out / "console.log"
curl = ["curl", "-q", "--noproxy", "*", "--http1.1", "--max-time", "8", "--connect-timeout", "3",
        "--include", "--raw", "--silent", "--show-error", "--verbose", "-H", "Connection: close"]


def get(tag):
    with (out / (tag + ".txt")).open("wb") as f, (out / (tag + ".trace")).open("wb") as e:
        r = sp.run(curl + ["http://127.0.0.1:%d/" % port], stdout=f, stderr=e)
    data = (out / (tag + ".txt")).read_bytes()
    note(tag, "GET / exit", r.returncode, "bytes", len(data),
         "status", data.partition(b"\r\n")[0][:40].decode("latin1") or "(no response)")
    return data


note("launch", label, "host port", port)
with serial.open("wb") as f, (out / "qemu.stderr").open("wb") as e:
    proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=f, stderr=e)
    try:
        note("pid", proc.pid)
        start = time.monotonic()
        time.sleep(3)
        ss("during")
        while proc.poll() is None and time.monotonic() - start < 240:
            time.sleep(1)
            log = serial.read_bytes()
            if done in log:
                break
            if b"Kernel panic" in log or log.count(b"Waiting for /dev/sda1") > 20:
                note("guest stopped early (panic / boot device missing)")
                break
        note("console marker seen after %ds: %s" % (time.monotonic() - start, done in serial.read_bytes()))
        if proc.poll() is None:
            get("http-get-root")
            ss("during")
    finally:
        if proc.poll() is None:
            note("terminating own VM", proc.pid)
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        note("qemu exit", proc.returncode)
        ss("after")
sys.exit(0 if proc.returncode == 0 else 1)
