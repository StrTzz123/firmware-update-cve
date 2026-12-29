#!/usr/bin/env python3
"""B03-16 lab VM driver. Run inside a private user+net namespace:

    unshare -Urn python3 -I emu_run.py <emu_dir> <out_dir> <max_seconds>

Starts (a) two plain-HTTP servers reachable from the guest at 192.168.1.2 -- port 80 plays the
on-path "update server" for http://update.snr.systems/update.xml (any Host), port 8000 serves lab
command files and test images -- and (b) the QEMU virt guest exactly as in the recorded Codex
run (Debian 6.1 arm64 kernel, vendor rootfs initramfs, vendor init), minus restrict=on so the
guest can reach the lab servers. Every HTTP request line is logged with a timestamp.
QEMU is closed through QMP 'quit' on exit (stop file, timeout or signal).
"""
import datetime
import http.server
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

emu = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
max_seconds = int(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
www = emu / "www"
build = emu / "build"
qmp = emu / "virt.qmp"
qmp.unlink(missing_ok=True)
stop = emu / "stop"
T0 = time.monotonic()
lock = threading.Lock()


def log(*items):
    line = "%s %7.1f %s" % (datetime.datetime.now().astimezone().isoformat(timespec="seconds"), time.monotonic() - T0, " ".join(str(x) for x in items))
    with lock:
        with (out / "run.log").open("a") as f:
            f.write(line + "\n")
        print(line, flush=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        with lock:
            with (out / "http_server.log").open("a") as f:
                f.write("%s port=%s %s %s Host=%r ua=%r\n" % (
                    datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"),
                    self.server.server_address[1], self.command, self.path,
                    self.headers.get("Host"), self.headers.get("User-Agent")))
        super().do_GET()

    def log_message(self, fmt, *args):
        pass


def serve(port):
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port),
                                          lambda *a, **k: Handler(*a, directory=str(www), **k))
    srv.daemon_threads = True
    srv.serve_forever()


subprocess.run(["ip", "link", "set", "lo", "up"], check=False)
threading.Thread(target=serve, args=(8000,), daemon=True).start()
threading.Thread(target=serve, args=(80,), daemon=True).start()
log("lab http servers up on :8000 (lab files) and :80 (on-path update server), root", www)

lan = "user,id=lan,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:0-192.168.1.1:80,hostfwd=tcp:127.0.0.1:0-192.168.1.1:443"
args = ["qemu-system-aarch64", "-name", "B03-16-poc", "-M", "virt", "-cpu", "cortex-a53", "-smp", "2", "-m", "1024", "-accel", "tcg",
        "-nodefaults", "-no-reboot", "-display", "none", "-monitor", "none",
        "-kernel", str(emu / "dl" / "linux"), "-initrd", str(build / "virt.cpio"), "-dtb", str(build / "board.dtb"),
        "-append", "console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 rdinit=/lab/init panic=-1 net.ifnames=0",
        "-serial", "file:%s" % (out / "console.log"),
        "-chardev", "file,id=diag,path=%s" % (out / "guest.log"), "-device", "virtio-serial-device", "-device", "virtconsole,chardev=diag",
        "-device", "virtio-rng-device",
        "-netdev", lan, "-device", "virtio-net-device,netdev=wan,mac=52:54:00:03:16:02",
        "-netdev", "hubport,id=wan,hubid=1", "-device", "virtio-net-device,netdev=lan,mac=52:54:00:03:16:01",
        "-qmp", "unix:%s,server=on,wait=off" % qmp,
        "-pidfile", str(emu / "virt.pid")]
# virtio_mmio enumerates the NICs in reverse device order on this kernel: wan listed first -> eth0 = lan
(out / "qemu.cmd").write_text(shlex.join(args) + "\n")
(out / "qemu.stderr").write_bytes(b"")
qout = (out / "qemu.stderr").open("ab")
vm = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=qout, stderr=subprocess.STDOUT)
log("QEMU started pid", vm.pid)
for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.settimeout(5)
for _ in range(100):
    if vm.poll() is not None:
        raise RuntimeError("QEMU exited during setup")
    try:
        sock.connect(str(qmp))
        break
    except (FileNotFoundError, ConnectionRefusedError):
        time.sleep(0.1)
stream = sock.makefile("rwb", buffering=0)
log("QMP greeting", stream.readline()[:80])


def qcmd(name, **kw):
    obj = {"execute": name}
    if kw:
        obj["arguments"] = kw
    stream.write(json.dumps(obj).encode() + b"\n")
    while True:
        raw = stream.readline()
        if not raw:
            raise EOFError()
        packet = json.loads(raw)
        if "event" not in packet:
            return packet["return"]


qcmd("qmp_capabilities")
listing = qcmd("human-monitor-command", **{"command-line": "info usernet"})
(out / "usernet.txt").write_text(listing)
ports = {int(g): int(h) for h, g in re.findall(r"127\.0\.0\.1\s+(\d+)\s+" + re.escape("192.168.1.1") + r"\s+(80|443)\s+", listing)}
log("host port forwards", ports)
probes = (out / "probes.txt")
probes.write_bytes(b"")


def request(endpoint, label):
    port = ports[80]
    cmd = ["curl", "-q", "--noproxy", "*", "-i", "-sS", "--connect-timeout", "3", "--max-time", "15", "--http1.1",
           "-H", "Host: 192.168.1.1", "-H", "Connection: close", "http://127.0.0.1:%d%s" % (port, endpoint)]
    r = subprocess.run(cmd, capture_output=True, timeout=25)
    data = r.stdout
    line = data.split(b"\r\n", 1)[0][:140]
    log(shlex.join(cmd), "exit", r.returncode, "bytes", len(data), line)
    with probes.open("ab") as f:
        f.write(("$ " + shlex.join(cmd) + "\n").encode() + data + b"\n" + r.stderr + ("\n[exit %d]\n" % r.returncode).encode())


try:
    ready = None
    done = False
    while time.monotonic() - T0 < max_seconds and vm.poll() is None:
        time.sleep(1)
        text = (out / "guest.log").read_bytes() + (out / "console.log").read_bytes()
        if b"Kernel panic" in text:
            log("Kernel panic seen")
            break
        if ready is None and b"readiness:" in text:
            ready = time.monotonic()
            log("vendor userland ready (runner saw fwupdate ubus object)")
        if ready is not None and not done and time.monotonic() - ready > 3:
            request("/", "http")
            done = True
        if b"=== B03-16 lab runner done ===" in text:
            log("lab runner finished")
            time.sleep(3)
            break
        if stop.exists():
            log("stop file")
            break
    else:
        log("loop ended (timeout or QEMU exit)")
finally:
    log("end of observations")
    if vm.poll() is None:
        try:
            qcmd("quit")
        except Exception as e:
            log("qmp quit failed:", repr(e))
        try:
            vm.wait(10)
        except subprocess.TimeoutExpired:
            vm.terminate()
            try:
                vm.wait(5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    log("QEMU exit", vm.returncode, "pid", vm.pid)
    qout.close()
