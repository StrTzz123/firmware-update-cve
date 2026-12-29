#!/usr/bin/env python3
"""B04-25 lab driver: fake "upgrade.magewell.net" + QEMU ARM virt running the vendor user space.

Start it through lab.sh, which puts everything into a private user+network namespace that has
only a loopback interface (unshare -Urn). The guest can therefore reach nothing but the fake
server on the host side of QEMU's slirp (guest address 10.0.2.2).

What runs inside the guest is the vendor Rev E ramdisk (sbox, nginx, busybox, ...), unmodified,
on a generic Debian armmp kernel. Only the initramfs overlay of build_initramfs.sh differs
(network, /etc/hosts, sbox log to console, guest agent).

Control files, polled while the VM runs (all under <work_dir>/ctl):
  cmd.sh       shell commands; handed once to the guest agent (S99zzagent) which runs them as root
  routes.json  [{"match": "<regex on the request path>", "status": 200, "body": "<text>"}
                | {"match": ..., "file": "<path>", "status": 200}]  -- replies of the fake server
  http.jsonl   one JSON object per line {"id","method","path","headers","body"}: sent through the
               host port forward to the guest web port (client appears to sbox as 10.0.2.2)
  STOP         create this file to stop QEMU and exit
Outputs (in <out_dir>): server.log (every upgrade-protocol request), console.log (serial),
  qemu-cmd.txt, probe_<id>.raw, result.json.
"""
import argparse
import hashlib
import http.client
import http.server
import json
import os
import pathlib
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--initrd", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--seconds", type=int, default=600)
ap.add_argument("--kernel", default=os.path.expanduser("~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"))
ap.add_argument("--mem", default="512")
args = ap.parse_args()

WORK = pathlib.Path(args.work)
CTL = WORK / "ctl"
WWW = WORK / "www"
OUT = pathlib.Path(args.out)
CTL.mkdir(parents=True, exist_ok=True)
WWW.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
SERVER_LOG = OUT / "server.log"
stop = threading.Event()
state = {"last_cmd": None, "served": 0}


def stamp():
    return time.strftime("%H:%M:%S") + ("[%5.1fs]" % (time.monotonic() - T0))


class Fake(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FakeUpdateServer/1.0"

    def log_message(self, *a):
        pass

    def _reply(self, code, body, ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _handle(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        path = self.path.split("?", 1)[0]
        if path not in ("/lab/cmd", "/lab/ping"):
            with SERVER_LOG.open("a") as f:
                f.write("---- %s %s %s %s  (client %s)\n" % (stamp(), self.command, self.path, self.request_version, self.client_address[0]))
                for k, v in self.headers.items():
                    f.write("%s: %s\n" % (k, v))
                f.write("[body %d bytes] %r\n" % (len(body), body[:4000]))
        if path == "/lab/cmd":
            p = CTL / "cmd.sh"
            data = p.read_bytes() if p.exists() else b""
            key = hashlib.sha256(data).hexdigest()
            if data.strip() and key != state["last_cmd"]:
                state["last_cmd"] = key
                return self._reply(200, data, "text/plain")
            return self._reply(200, b"", "text/plain")
        if path.startswith("/lab/"):
            p = WWW / path[len("/lab/"):]
            if p.is_file():
                return self._reply(200, p.read_bytes(), "application/octet-stream")
            return self._reply(404, b"lab file not found\n", "text/plain")
        routes_p = CTL / "routes.json"
        routes = json.loads(routes_p.read_text()) if routes_p.exists() else []
        for r in routes:
            if re.search(r["match"], self.path):
                body_out = pathlib.Path(r["file"]).read_bytes() if "file" in r else r["body"].encode()
                return self._reply(int(r.get("status", 200)), body_out, r.get("type", "application/json"), r.get("headers"))
        return self._reply(404, b'{"error":"no route"}\n')

    do_GET = _handle
    do_POST = _handle
    do_HEAD = _handle


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


T0 = time.monotonic()
srv = Server(("127.0.0.1", 80), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()

# Host port forward for requests to the guest web server (inside the namespace).
s = socket.socket()
s.bind(("127.0.0.1", 0))
HOST_PORT = s.getsockname()[1]
s.close()
cmd = ["qemu-system-arm", "-M", "virt,highmem=off", "-cpu", "cortex-a15", "-m", args.mem, "-smp", "1",
       "-display", "none", "-monitor", "none", "-serial", "stdio", "-no-reboot",
       "-kernel", args.kernel, "-initrd", args.initrd,
       "-append", "console=ttyAMA0,115200 rdinit=/init loglevel=4 mw_total_mem=%s mw_os_mem=352" % args.mem,
       "-netdev", "user,id=n0,ipv6=off,hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80" % HOST_PORT,
       "-device", "virtio-net-device,netdev=n0", "-device", "virtio-rng-device"]
(OUT / "qemu-cmd.txt").write_text(
    "# namespace: unshare -Urn; ip link set lo up; fake server 127.0.0.1:80 (pid %d)\n$ " % os.getpid()
    + " ".join(shlex.quote(c) for c in cmd) + "\n")
print(stamp(), "fake server 127.0.0.1:80, guest:80 -> 127.0.0.1:%d" % HOST_PORT, flush=True)


def on_signal(signum, frame):
    stop.set()


for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, on_signal)

console = (OUT / "console.log").open("wb", buffering=0)
err = (OUT / "qemu-stderr.log").open("wb", buffering=0)
proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=console, stderr=err, cwd=str(WORK))
print(stamp(), "QEMU pid", proc.pid, flush=True)


def probe_loop():
    f = CTL / "http.jsonl"
    pos = f.stat().st_size if f.exists() else 0
    while not stop.is_set():
        if f.exists():
            size = f.stat().st_size
            if size < pos:
                pos = 0
            if size > pos:
                with f.open("rb") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
                    pos = fh.tell()
                for line in chunk.decode("utf-8", "replace").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        q = json.loads(line)
                    except ValueError:
                        continue
                    try:
                        c = http.client.HTTPConnection("127.0.0.1", HOST_PORT, timeout=20)
                        hdr = dict(q.get("headers") or {})
                        body = (q.get("body") or "").encode()
                        if body and "Content-Length" not in (k.title() for k in hdr):
                            hdr["Content-Length"] = str(len(body))
                        c.request(q.get("method", "GET"), q["path"], body=body, headers=hdr)
                        r = c.getresponse()
                        data = r.read()
                        raw = ("HTTP/1.1 %d %s\r\n" % (r.status, r.reason)).encode()
                        raw += b"".join(("%s: %s\r\n" % (k, v)).encode() for k, v in r.getheaders())
                        raw += b"\r\n" + data
                        c.close()
                    except Exception as e:  # record the failure instead of dying
                        raw = ("[probe error: %r]\n" % (e,)).encode()
                    (OUT / ("probe_%s.raw" % q.get("id", stamp().replace(":", "")))).write_bytes(raw)
                    with SERVER_LOG.open("a") as lg:
                        lg.write("==== %s host->guest %s %s -> %s\n" % (stamp(), q.get("method", "GET"), q["path"], raw.split(b"\r\n", 1)[0].decode("latin1")))
        time.sleep(0.5)


threading.Thread(target=probe_loop, daemon=True).start()

deadline = time.monotonic() + args.seconds
try:
    while not stop.is_set() and time.monotonic() < deadline and proc.poll() is None:
        if (CTL / "STOP").exists():
            break
        time.sleep(1)
finally:
    stop.set()
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    console.close()
    err.close()
    srv.shutdown()
    csize = (OUT / "console.log").stat().st_size
    (OUT / "result.json").write_text(json.dumps({
        "qemu_pid": proc.pid, "qemu_rc": proc.returncode, "console_bytes": csize,
        "host_port": HOST_PORT, "ran_seconds": round(time.monotonic() - T0, 1),
        "server_requests_logged": SERVER_LOG.read_text().count("---- ") if SERVER_LOG.exists() else 0,
    }, indent=1) + "\n")
    print(stamp(), "QEMU exited rc=%s, console %d bytes" % (proc.returncode, csize), flush=True)
