#!/usr/bin/env python3
"""Boot the unmodified vendor userland of B08-03 (Linksys Velop MX5300, ARMv7/uClibc) in
qemu-system-arm (-M virt, Debian armmp kernel, vendor rootfs as initramfs, vendor /sbin/init)
and collect the lab output.

usage: launch.py --work <report_dir>/_work --out <run dir> [--max-wait 540]

Host-side only. The guest network is `restrict=on` (no route to the host or the Internet);
ports 80/443 of the guest are forwarded to 127.0.0.1 for read-only HTTP probes.
Outputs in <run dir>: console.log (serial), poc.log (PoC transcript), diag.log (snapshots),
http-root.raw, qemu.argv, ports.json, qemu.stderr, run.log.
"""
import argparse
import contextlib
import datetime
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import socket
import subprocess as sp
import sys
import time


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def stop(sig, frame):
    raise SystemExit(128 + sig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kernel-dir", default="~/datasets/kernels/arm_virt")
    ap.add_argument("--max-wait", type=int, default=540)
    a = ap.parse_args()
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stop)
    work = pathlib.Path(a.work).resolve()
    dest = pathlib.Path(a.out).resolve()
    kdir = pathlib.Path(os.path.expanduser(a.kernel_dir))
    dest.mkdir(parents=True, exist_ok=True)
    initrd = work / "boot-poc.cpio.gz"
    kernel = kdir / "vmlinuz-6.1.0-50-armmp"
    for p in (initrd, kernel):
        if not p.is_file():
            raise SystemExit(f"missing {p}")
    prior = sp.run(["pgrep", "-a", "qemu-system"], stdout=sp.PIPE, text=True).stdout
    if f"{work}/" in prior:
        raise SystemExit("another QEMU of this workspace is still running")

    with contextlib.ExitStack() as stack:
        ports = {}
        for gport in (80, 443):
            s = stack.enter_context(socket.socket())
            s.bind(("127.0.0.1", 0))
            ports[gport] = s.getsockname()[1]
    (dest / "ports.json").write_text(json.dumps(ports) + "\n")
    net = "user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=192.168.1.15"
    for gport, hport in ports.items():
        net += f",hostfwd=tcp:127.0.0.1:{hport}-192.168.1.1:{gport}"
    args = ["qemu-system-arm", "-name", "B08-03-poc", "-accel", "tcg", "-M", "virt,highmem=off",
            "-cpu", "cortex-a15", "-smp", "2", "-m", "960M", "-nodefaults", "-display", "none",
            "-monitor", "none", "-no-reboot", "-pidfile", str(work / "vm.pid"),
            "-kernel", str(kernel), "-initrd", str(initrd),
            "-append", "console=ttyAMA0,115200 rdinit=/lab/entry.sh rootfstype=ramfs loglevel=7 "
                       "panic=-1 net.ifnames=0",
            "-serial", f"file:{dest / 'console.log'}",
            "-device", "virtio-serial-device,id=vs",
            "-chardev", f"file,id=diag,path={dest / 'diag.log'}",
            "-device", "virtserialport,chardev=diag,name=lab.diag",
            "-chardev", f"file,id=poc,path={dest / 'poc.log'}",
            "-device", "virtserialport,chardev=poc,name=lab.poc",
            "-device", "virtio-rng-device",
            "-netdev", net, "-device", "virtio-net-device,netdev=n0,mac=52:54:00:08:03:01"]
    for i in range(1, 6):          # the firmware expects a 6-port switch: 5 stub NICs
        args += ["-netdev", f"hubport,id=stub{i},hubid={i}",
                 "-device", f"virtio-net-device,netdev=stub{i},mac=52:54:00:08:03:{16 + i:02x}"]
    (dest / "qemu.argv").write_text(shlex.join(args) + "\n")
    log = (dest / "run.log").open("a")

    def record(msg):
        line = f"{stamp()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    def read(name):
        p = dest / name
        return p.read_bytes() if p.exists() else b""

    def curl(tag):
        if vm.poll() is not None:
            return
        cmd = ["curl", "-q", "--noproxy", "*", "--http1.1", "--connect-timeout", "3", "--max-time", "10",
               "-isS", "-H", "Host: 192.168.1.1", "-H", "Connection: close",
               f"http://127.0.0.1:{ports[80]}/"]
        with (dest / f"http-{tag}.raw").open("wb") as out, (dest / f"http-{tag}.stderr").open("wb") as err:
            rc = sp.run(cmd, stdout=out, stderr=err).returncode
        raw = read(f"http-{tag}.raw")
        status = raw.split(b"\r\n", 1)[0].decode(errors="replace") if raw else ""
        title = re.search(rb"<title>(.*?)</title>", raw, re.S | re.I)
        record(f"http-{tag}: curl exit={rc} status='{status}' bytes={len(raw)} "
               f"title={title.group(1).decode(errors='replace').strip() if title else None!r}")

    record(f"launching pid-file={work / 'vm.pid'} forwards={ports}")
    with (dest / "qemu.stderr").open("wb") as err:
        vm = sp.Popen(args, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=err)
    start = time.monotonic()
    probed = False
    try:
        while vm.poll() is None and time.monotonic() - start < a.max_wait:
            time.sleep(1)
            if not probed and b":80 " in read("diag.log") and b"LISTEN" in read("diag.log"):
                curl("first")
                probed = True
            if b"=== LAB POC END ===" in read("poc.log"):
                record("PoC transcript complete")
                break
            if b"Kernel panic" in read("console.log"):
                record("kernel panic in console.log")
                break
        if vm.poll() is None:
            curl("final")
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(10)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        record(f"reaped pid={vm.pid} returncode={vm.returncode} elapsed={time.monotonic() - start:.1f}s")
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
