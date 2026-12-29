"""Boot the vendor userland in qemu-system-arm (virt) and drive the factoryd PoC.

    python3 -I runpoc.py <rootfs> <kerneldir> <guestdir> <poc_script> <dest_dir>

Recipe adapted from emulation_evidence/runvm.py + mkinitrd.py (Codex pass): the extracted
rootfs is packed into a newc initramfs, /lab/init loads virtio and execs the vendor
/linuxrc, so the vendor init chain (rc.sysinit -> system_start -> 'mini' fallback ->
/usr/lib/calibration/start -> factoryd -d) runs unmodified in guest RAM.
TCP/7777 of the guest is forwarded to a dynamic 127.0.0.1 port.
"""
import datetime
import json
import os
import re
import shlex
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path

rootfs, kerneldir, guest, poc, dest = map(Path, sys.argv[1:])
dest = dest.resolve()
dest.mkdir(parents=True, exist_ok=True)
serial = dest / "console.log"
guest_ip = "192.168.2.66"
PY = sys.executable


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def free_ports(n):
    handles, ports = [], []
    for _ in range(n):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        handles.append(s)
        ports.append(s.getsockname()[1])
    for s in handles:
        s.close()
    return ports


(h7777,) = free_ports(1)
initrd = dest / "boot.cpio.gz"
sp.run([PY, "-I", str(Path(__file__).resolve().parent / "mkinitrd.py"), str(rootfs),
        str(kerneldir / "modules"), str(initrd), str(guest)], check=True)
net = ("user,id=nic0,restrict=on,net=192.168.2.0/24,host=192.168.2.1,"
       f"hostfwd=tcp:127.0.0.1:{h7777}-{guest_ip}:7777")
args = ["qemu-system-arm", "-name", "B07-08-poc", "-no-user-config", "-M", "virt,highmem=off",
        "-cpu", "cortex-a15", "-m", "384", "-accel", "tcg",
        "-kernel", str(kerneldir / "vmlinuz-6.1.0-50-armmp"), "-initrd", str(initrd),
        "-append", "console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7 panic=0 labmode=poc",
        "-display", "none", "-monitor", "none", "-serial", "file:" + str(serial), "-no-reboot",
        "-netdev", net, "-device", "virtio-net-device,netdev=nic0", "-pidfile", str(dest / "vm.pid")]
(dest / "qemu-command.txt").write_text(shlex.join(args) + "\n")
meta = {"mode": "poc", "start_utc": now(), "guest": guest_ip, "host_port_7777": h7777, "steps": []}


def record():
    (dest / "run.json").write_text(json.dumps(meta, indent=2) + "\n")


def serial_text():
    return re.sub(rb"\x1b\[[0-9;]*[a-zA-Z]", b"", serial.read_bytes()).replace(b"\r", b"") if serial.exists() else b""


def wait_for(token, limit):
    end = time.monotonic() + limit
    while vm.poll() is None and time.monotonic() < end:
        if token in serial_text():
            return True
        time.sleep(0.5)
    return False


def stop(*a):
    raise SystemExit(130)


for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig, stop)
serial.write_bytes(b"")
with (dest / "qemu.stderr.log").open("wb") as err:
    vm = sp.Popen(args, stdin=sp.DEVNULL, stdout=err, stderr=err)
    try:
        meta["pid"] = vm.pid
        record()
        ok = wait_for(b"== LAB READY ==", 150)
        meta["steps"].append({"wait": "LAB READY", "ok": ok, "t": now()})
        record()
        if ok:
            with (dest / "poc_stdout.txt").open("wb") as out:
                r = sp.run([PY, "-I", str(poc), "--host", "127.0.0.1", "--port", str(h7777),
                            "--transcript", str(dest / "poc_transcript.txt")], stdout=out, stderr=sp.STDOUT, timeout=400)
            meta["poc_exit"] = r.returncode
            meta["steps"].append({"poc": "done", "rc": r.returncode, "t": now()})
            record()
            ok2 = wait_for(b"== LAB END POC ==", 200)
            meta["steps"].append({"wait": "LAB END POC", "ok": ok2, "t": now()})
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(8)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta.update(qemu_exit=vm.returncode, stop_utc=now())
        record()
        print(json.dumps(meta, indent=2))
