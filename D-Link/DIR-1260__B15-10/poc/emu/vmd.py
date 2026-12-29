#!/usr/bin/env python3
"""Full-system QEMU driver for the D-Link DIR-1260 (B15-10) auto-update MITM PoC.

Start it inside a loopback-only user network namespace (run_vm.sh does this):
    unshare -Urn sh -c 'ip link set lo up; exec python3 vmd.py ...'
so that the guest can only ever talk to the fake update server started here (TCP/80, UDP/53 on
127.0.0.1 of the namespace = slirp host address 192.168.0.2 for the guest). Nothing leaves the host.

What it does
  * boots the UNMODIFIED vendor user space (firmware SquashFS repacked as initramfs, vendor
    /sbin/init as PID 1, Debian Malta kernel + matching modules, static BusyBox) - the recipe
    recorded in emulation_evidence/ by Codex;
  * second UART (ttyS1) is a lab shell; this driver sends it scripts found in <out>/cmds/*.cmd
    (one shell line per line, optional first line "#timeout=SECONDS") and stores the output in
    <out>/cmds/*.out;
  * <out>/STOP ends the VM (also SIGTERM), a guest reboot ends it too (-no-reboot).
"""
import argparse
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
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fake_server  # noqa: E402


class Console(threading.Thread):
    def __init__(self, path, log):
        threading.Thread.__init__(self, daemon=True)
        self.path, self.log = str(path), open(log, "wb")
        self.buf = b""
        self.sock = None

    def run(self):
        while True:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(self.path)
            except OSError:
                time.sleep(0.5)
                continue
            self.sock = s
            try:
                while True:
                    d = s.recv(65536)
                    if not d:
                        break
                    self.log.write(d)
                    self.log.flush()
                    self.buf += d
                    if len(self.buf) > 8 * 1024 * 1024:
                        self.buf = self.buf[-4 * 1024 * 1024:]
            except OSError:
                pass
            self.sock = None


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--initrd", required=True)
    ap.add_argument("--fake-config", required=True)
    ap.add_argument("--memory", default="320")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cmds").mkdir(exist_ok=True)

    state = fake_server.State(a.fake_config, str(out / "fake_server.log"))
    # 192.0.2.1 = address the emulated router resolves every name to without an upstream DNS;
    # the namespace has loopback only, so 0.0.0.0 here is reachable from the guest alone.
    fake_server.start(state, ("0.0.0.0", 80), ("0.0.0.0", 53))
    print("[vmd] %s fake update server listening on :80 and :53 (loopback-only netns, also 192.0.2.1)" % now(), flush=True)

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    web_port = s.getsockname()[1]
    s.close()
    argv = ["qemu-system-mipsel", "-name", "B15-10-mitmpoc", "-M", "malta", "-cpu", "24Kf", "-m", a.memory,
            "-accel", "tcg", "-kernel", a.kernel, "-initrd", a.initrd,
            "-append", "console=ttyS0 rdinit=/lab/init rootfstype=ramfs panic=0 loglevel=4 lab.poc",
            "-display", "none", "-monitor", "none",
            "-serial", "file:" + str(out / "console.log"),
            "-serial", "unix:" + str(out / "ttyS1.sock") + ",server=on,wait=off",
            "-nic", "user,model=pcnet,restrict=off,net=192.168.0.0/24,host=192.168.0.2,"
                    "hostfwd=tcp:127.0.0.1:%d-192.168.0.1:80" % web_port,
            "-no-reboot", "-pidfile", str(out / "vm.pid")]
    (out / "qemu.cmd").write_text(shlex.join(argv) + "\n")
    info = {"start": now(), "qemu": shlex.join(argv), "web_host_port": web_port, "cmds": []}
    console = Console(out / "ttyS1.sock", out / "ttyS1.log")
    console.start()
    stop = {"flag": False}

    def on_term(sig, frame):
        stop["flag"] = True

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, on_term)

    def save():
        (out / "run.json").write_text(json.dumps(info, indent=1) + "\n")

    def run_cmd(path):
        name = path.name[:-len(".running")]
        timeout = 120
        lines = []
        for l in path.read_text().split("\n"):
            if l.startswith("#timeout="):
                timeout = int(l.split("=", 1)[1])
            elif l.strip() and not l.startswith("#"):
                lines.append(l)
        rec = {"cmd": name, "start": now(), "timeout": timeout}
        t0 = time.time()
        if console.sock is None:
            text = "!! no serial console connection\n"
            rc = None
        else:
            time.sleep(0.3)
            pos = len(console.buf)
            console.sock.sendall(b"@@BEGIN\n")
            for l in lines:
                console.sock.sendall(l.encode() + b"\n")
                time.sleep(0.12)
            console.sock.sendall(b"@@END\n")
            m = None
            found = None
            while time.time() - t0 < timeout:
                m = re.search(rb"@@RC=(\d+)@@", console.buf[pos:])
                if m and (console.buf[pos:].count(b"@@RC=") >= 2 or (found and time.time() - found > 1.5)):
                    break
                if m and not found:
                    found = time.time()
                time.sleep(0.2)
            time.sleep(0.5)
            data = console.buf[pos:]
            if len(console.buf) < pos:
                data = console.buf
            text = data.decode("utf-8", "replace").replace("\r\r\n", "\n").replace("\r\n", "\n")
            rc = int(m.group(1)) if m else None
        rec.update(end=now(), rc=rc, seconds=round(time.time() - t0, 1))
        info["cmds"].append(rec)
        (out / "cmds" / (name + ".out")).write_text(
            "##### %s  %s  rc=%s  (%.1fs)\n%s" % (name, rec["start"], rc, rec["seconds"], text))
        save()
        print("[vmd] %s cmd %s rc=%s (%.1fs)" % (now(), name, rc, rec["seconds"]), flush=True)

    with open(out / "qemu.log", "wb") as err:
        vm = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=err, stderr=err, cwd=str(out))
    info["pid"] = vm.pid
    save()
    print("[vmd] %s QEMU pid %d started" % (now(), vm.pid), flush=True)
    probed = False
    try:
        while True:
            if (out / "STOP").exists():
                stop["flag"] = True
            # guest commands are only meaningful once the lab shell is up ([B15] ready)
            for p in (sorted((out / "cmds").glob("*.cmd")) if probed else []):
                run = out / "cmds" / (p.stem + ".running")
                p.rename(run)
                run_cmd(run)
                run.rename(out / "cmds" / (p.stem + ".done"))
            if not probed and b"[B15] ready" in console.buf:
                probed = True
                info["ready"] = now()
                print("[vmd] %s guest reports [B15] ready" % now(), flush=True)
                try:
                    r = urllib.request.urlopen("http://127.0.0.1:%d/" % web_port, timeout=10)
                    body = r.read()
                    hdr = str(r.headers)
                    code = r.status
                except urllib.error.HTTPError as e:
                    body, hdr, code = e.read(), str(e.headers), e.code
                except Exception as e:  # noqa: BLE001
                    body, hdr, code = b"", "", repr(e)
                (out / "web_probe.txt").write_text(
                    "GET http://127.0.0.1:%d/  (hostfwd -> guest 192.168.0.1:80, vendor anweb)\nHTTP status: %s\n%s\n%s\n"
                    % (web_port, code, hdr, body[:600].decode("utf-8", "replace")))
                print("[vmd] %s web probe: %s" % (now(), code), flush=True)
            if vm.poll() is not None:
                info["qemu_exit"] = vm.returncode
                print("[vmd] %s QEMU exited with %s" % (now(), vm.returncode), flush=True)
                break
            if stop["flag"]:
                vm.terminate()
                try:
                    vm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()
                info["qemu_exit"] = vm.returncode
                print("[vmd] %s QEMU terminated" % now(), flush=True)
                break
            time.sleep(0.2)
    finally:
        info["end"] = now()
        save()
        print("[vmd] %s done; fake server served %d requests" % (now(), len(state.hits)), flush=True)


if __name__ == "__main__":
    main()
