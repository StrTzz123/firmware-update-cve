#!/usr/bin/env python3
"""INSYS icom EBW 2.12.22 - full-system QEMU lab for the unsigned-firmware PoC.

Run it INSIDE a loopback-only user network namespace (the only network the emulated router can
reach is a fake "update server" started by this script on the host loopback):

    unshare -Urn sh -c 'ip link set lo up; exec python3 -I emu_lab.py --work W --out O --ttl 1200'

What it does
  * concatenates the vendor initramfs (W/ebw.cpio, unchanged) with a small lab cpio overlay
    (/lab/init = volatile flash preparation + root shell on the 2nd UART, used to drive the test);
  * boots it with the OABI-compatible Linux 6.1.100 kernel built by the earlier emulation pass
    (W/zImage-6.1.100-oabi) on qemu-system-arm -M virt; the vendor user space (busybox init,
    /etc/rc -> startup_rsmall, thttpd, ...) starts unmodified from the vendor initramfs;
  * starts a fake update server on 127.0.0.1:8000 that logs every request in O/httpd.log and
    serves <name>.tar.gz = forged image + <name>.md5 built on the fly;
  * exposes a control socket W/ctl.sock (JSON lines, see emu_ctl.py):
        {"op":"sh","cmd":"...","wait":3}      run a command in the guest root shell, return output
        {"op":"sh_start","cmd":"..."}         start a background job in the guest shell
        {"op":"http","method":"GET","path":"/","auth":true,"headers":{},"body":"...","body_file":"..."}
        {"op":"set","image_id":"99","forged":"/path/to/forged_uImage"}
        {"op":"log","n":40}                   tail of the fake server log
        {"op":"stop"}                         terminate QEMU and exit
Only the HTTP port of the emulated device is forwarded (127.0.0.1:8080 inside the namespace).
"""
import argparse
import base64
import hashlib
import http.client
import http.server
import io
import json
import os
import shlex
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import threading
import time
import zlib

LAB_INIT = r"""#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "[LAB] $(cat /proc/uptime) mtd map:"; cat /proc/mtd
magic="$(dd if=/dev/mtdblock13 bs=4 count=1 2>/dev/null | /bin/busybox od -An -tx1 | /bin/busybox tr -d ' \n')"
if [ "$magic" = "27051956" ]; then
  echo "[LAB] system partition already holds an image (magic $magic) - keeping flash contents"
else
  echo "[LAB] first boot: preparing volatile flash (vendor images) and default configuration"
  cp /dev/dev.tar.gz /lab/dev.tar.gz
  mount -t devtmpfs devtmpfs /dev
  cp /lab/dev.tar.gz /dev/dev.tar.gz
  dd if=/lab/system.uimage of=/dev/mtdblock13 bs=4096
  dd if=/lab/data.sqfs of=/dev/mtdblock14 bs=4096
  dd if=/lab/env.bin of=/dev/mtdblock1 bs=4096 seek=32
  dd if=/lab/env.bin of=/dev/mtdblock11 bs=4096
  sync
  if mount -t jffs2 /dev/mtdblock15 /etc_flash; then
    cp -a /etc/. /etc_flash/
    echo "__LABPASSWD__" > /etc_flash/htpasswd_changed
    sync
    ls -l /etc_flash/htpasswd_changed
    umount /etc_flash
  fi
fi
umount /sys
umount /proc
stty raw -echo < /dev/ttyAMA1 2> /dev/null
( cat /dev/ttyAMA1 | /bin/sh > /dev/ttyAMA1 2>&1 ) &
echo "[LAB] starting original /init"
exec /init
"""


def cpio_newc(entries):
    """entries: list of (name, mode, data)."""
    out = bytearray()
    for i, (name, mode, data) in enumerate(entries):
        nb = name.encode() + b"\0"
        fields = [i + 100, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(nb), 0]
        out += b"070701" + b"".join(b"%08X" % f for f in fields) + nb
        out += b"\0" * ((-len(out)) % 4)
        out += data
        out += b"\0" * ((-len(out)) % 4)
    nb = b"TRAILER!!!\0"
    out += b"070701" + b"".join(b"%08X" % f for f in [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(nb), 0]) + nb
    out += b"\0" * ((-len(out)) % 4)
    out += b"\0" * ((-len(out)) % 512)
    return bytes(out)


class Lab:
    def __init__(self, a):
        self.a = a
        self.work, self.out = a.work, a.out
        self.forged = a.forged
        self.image_id = a.image_id
        self.serve_kinds = set(a.serve.split(","))
        self.bad_md5 = False          # control run: ship a .md5 that does not match the image
        self.http_n = 0
        self.stop_evt = threading.Event()
        self.serial_buf = bytearray()
        self.serial_lock = threading.Lock()
        self.log_lock = threading.Lock()

    def httpd_log(self, line):
        with self.log_lock:
            with open(os.path.join(self.out, "httpd.log"), "a") as fh:
                fh.write(f"{time.strftime('%H:%M:%S')} {line}\n")

    # ---------------- fake update server ----------------
    def serve(self, handler):
        ua = handler.headers.get("User-Agent", "")
        host = handler.headers.get("Host", "")
        auth = handler.headers.get("Authorization", "")
        line = (f"{handler.client_address[0]}:{handler.client_address[1]} {handler.command} "
                f"{handler.path} Host={host} UA={ua} Auth={auth}")
        self.httpd_log(line)
        if handler.command != "GET":
            handler.send_error(405)
            return
        path = handler.path.split("?")[0]
        base = path.rstrip("/").split("/")[-1]
        if base == "image-id":
            body = (self.image_id + "\n").encode()
            ctype = "text/plain"
        elif base.endswith(".tar.gz"):
            # <N>.<type>.tar.gz  ->  members <type> + <type>.md5 (and, harmlessly, <N>.<type> + .md5)
            stem = base[:-len(".tar.gz")]
            kind = stem.split(".", 1)[1] if "." in stem else stem
            if kind not in self.serve_kinds:
                handler.send_error(404, "not found")
                self.httpd_log("    -> 404 (lab server only offers: %s)" % ",".join(sorted(self.serve_kinds)))
                return
            img = open(self.forged, "rb").read()
            md5 = "0" * 32 if self.bad_md5 else hashlib.md5(img).hexdigest()
            names = []
            for nm in (kind, stem):
                if nm not in names:
                    names.append(nm)
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                for nm in names:
                    for suffix, data in (("", img), (".md5", f"{md5}  {nm}\n".encode())):
                        ti = tarfile.TarInfo(nm + suffix)
                        ti.size = len(data)
                        ti.mode = 0o644
                        ti.mtime = 1671440517
                        tf.addfile(ti, io.BytesIO(data))
            body = buf.getvalue()
            ctype = "application/x-gtar"
            self.httpd_log(f"    -> 200: forged tarball, members {[n + s for n in names for s in ('', '.md5')]} "
                          f"(image {len(img)} bytes, md5 {md5}); tar.gz {len(body)} bytes")
        else:
            handler.send_error(404, "not found")
            self.httpd_log("    -> 404")
            return
        handler.send_response(200)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        self.httpd_log(f"    -> 200 {len(body)} bytes")


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.server.lab.serve(self)

    def log_message(self, *args):
        pass


def readfile(p, limit=None):
    with open(p, "rb") as fh:
        return fh.read(limit) if limit else fh.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ttl", type=int, default=1200)
    ap.add_argument("--forged", required=True)
    ap.add_argument("--image_id", default="99")
    ap.add_argument("--serve", default="system", help="tarball kinds the fake server offers (system,data,...)")
    ap.add_argument("--password", default="labpass")
    ap.add_argument("--hash", default="", help="crypt() hash of --password (DES crypt from the vendor era)")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    lab = Lab(a)
    lab.httpd_log(f"lab start; forged={a.forged} image_id={a.image_id}")

    # ---- lab cpio overlay ----
    if a.hash:
        des = a.hash
    else:  # OpenSSL 3 has no DES crypt(); an MD5-crypt hash (glibc crypt() understands $1$) is used
        des = subprocess.run(["openssl", "passwd", "-1", "-salt", "4ab0607lab", a.password],
                             capture_output=True, text=True, check=True).stdout.strip()
    init = LAB_INIT.replace("__LABPASSWD__", "insys:" + des).encode()
    env = (b"RSMALL=1\0NAND=0\0ethaddr=52:54:00:06:07:01\0serialnumber=B0607LAB\0\0").ljust(65532, b"\0")
    envb = struct.pack("<I", zlib.crc32(env)) + env
    overlay = cpio_newc([
        ("lab", 0o40755, b""),
        ("lab/init", 0o100755, init),
        ("lab/env.bin", 0o100644, envb),
        ("lab/system.uimage", 0o100644, readfile(os.path.join(a.work, "system.uimage"))),
        ("lab/data.sqfs", 0o100644, readfile(os.path.join(a.work, "data.sqfs"))),
    ])
    with open(os.path.join(a.work, "lab.cpio"), "wb") as fh:
        fh.write(readfile(os.path.join(a.work, "ebw.cpio")))
        fh.write(overlay)
    with open(os.path.join(a.out, "lab-init.txt"), "wb") as fh:
        fh.write(init)
    lab.httpd_log(f"lab web password for user insys: {a.password} (htpasswd_changed: insys:{des})")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    srv.lab = lab
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    parts = ",".join(["256k"] * 13 + ["4m(kernel)", "4m(data)", "2m(config)", "1m(oem)", "-(local)"])
    append = ('console=ttyAMA0,115200 rdinit=/lab/init panic=10 loglevel=7 mtdram.total_size=16384 '
              f'"mtdparts=mtdram test device:{parts}"')
    cmd = ["qemu-system-arm", "-name", "B06-07-poc", "-no-user-config", "-nodefaults", "-display",
           "none", "-monitor", f"unix:{a.work}/mon.sock,server,nowait",
           "-serial", f"file:{a.out}/console.log",
           "-serial", f"unix:{a.work}/ttyAMA1.sock,server,nowait",
           "-M", "virt", "-cpu", "cortex-a15", "-accel", "tcg", "-m", "256M", "-smp", "1",
           "-kernel", os.path.join(a.work, "zImage-6.1.100-oabi"),
           "-initrd", os.path.join(a.work, "lab.cpio"), "-append", append,
           "-pidfile", os.path.join(a.work, "qemu.pid"),
           "-netdev", "user,id=n0,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,"
                      "hostfwd=tcp:127.0.0.1:8080-192.168.1.1:80",
           "-device", "virtio-net-device,netdev=n0,mac=52:54:00:06:07:01",
           "-object", "rng-random,id=rng0,filename=/dev/urandom",
           "-device", "virtio-rng-device,rng=rng0"]
    with open(os.path.join(a.out, "qemu.cmd"), "w") as fh:
        fh.write(shlex.join(cmd) + "\n")
    qlog = open(os.path.join(a.out, "qemu.log"), "wb")
    vm = subprocess.Popen(cmd, stdout=qlog, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    lab.httpd_log(f"qemu pid {vm.pid} started {time.strftime('%H:%M:%S')}")
    ttylog = open(os.path.join(a.out, "ttyAMA1.log"), "wb")
    conn = {"s": None}

    def tty_send(data):
        if conn["s"] is None:
            raise RuntimeError("guest shell not connected yet")
        conn["s"].sendall(data)

    def serial_reader():
        s = None
        for attempt in range(2000):
            if s is None:
                s = socket.socket(socket.AF_UNIX)
                try:
                    s.connect(os.path.join(a.work, "ttyAMA1.sock"))
                except OSError:
                    s.close()
                    s = None
                    time.sleep(0.5)
                    continue
            conn["s"] = s
            try:
                b = s.recv(65536)
            except OSError:
                b = b""
            if not b:                 # QEMU dropped the chardev client (e.g. guest reset): reconnect
                try:
                    s.close()
                except OSError:
                    pass
                s = None
                conn["s"] = None
                time.sleep(1.0)
                continue
            if lab.stop_evt.is_set():
                return
            with lab.serial_lock:
                lab.serial_buf += b
                if len(lab.serial_buf) > 2_000_000:
                    del lab.serial_buf[:1_000_000]
            ttylog.write(b)
            ttylog.flush()

    threading.Thread(target=serial_reader, daemon=True).start()

    # ---------------- control socket ----------------
    def ctl_sh(req):
        wait = float(req.get("wait", 2.0))
        tag = f"__RC{int(time.time() * 1000) % 100000}__"
        with lab.serial_lock:
            start = len(lab.serial_buf)
        tty_send((req["cmd"].rstrip("\n") + f"; echo {tag}$?\n").encode())
        deadline = time.time() + wait
        while time.time() < deadline:
            with lab.serial_lock:
                data = bytes(lab.serial_buf[start:])
            if tag.encode() in data:
                time.sleep(0.15)
                with lab.serial_lock:
                    data = bytes(lab.serial_buf[start:])
                break
            time.sleep(0.1)
        return {"out": data.decode("latin1"), "timeout": (tag not in data.decode("latin1"))}

    def ctl_http(req):
        n = lab.http_n = lab.http_n + 1
        body = None
        if req.get("body_file"):
            body = readfile(req["body_file"])
        elif req.get("body") is not None:
            body = req["body"] if isinstance(req["body"], bytes) else req["body"].encode()
        headers = dict(req.get("headers") or {})
        if req.get("auth"):
            headers["Authorization"] = "Basic " + base64.b64encode(
                f"insys:{a.password}".encode()).decode()
        if body is not None and "Content-Length" not in headers:
            headers["Content-Length"] = str(len(body))
        c = http.client.HTTPConnection("127.0.0.1", req.get("port", 8080), timeout=req.get("timeout", 60))
        c.request(req.get("method", "GET"), req["path"], body=body, headers=headers)
        r = c.getresponse()
        raw = r.read()
        hdrs = dict(r.getheaders())
        with open(os.path.join(a.out, f"http_{n:02d}.txt"), "wb") as fh:
            fh.write(f"{req.get('method', 'GET')} {req['path']} -> {r.status} {r.reason}\n".encode())
            fh.write(json.dumps(hdrs).encode() + b"\n\n")
            fh.write(raw)
        lab.httpd_log(f"probe {n}: {req.get('method', 'GET')} {req['path']} -> {r.status} {r.reason} "
                      f"{len(raw)} bytes")
        txt = raw[:int(req.get("max", 6000))]
        return {"n": n, "status": r.status, "reason": r.reason, "headers": hdrs,
                "bytes": len(raw), "body": txt.decode("latin1")}

    def ctl(req):
        op = req.get("op")
        if op == "sh":
            return ctl_sh(req)
        if op == "http":
            return ctl_http(req)
        if op == "sh_start":
            tty_send((req["cmd"].rstrip("\n") + "\n").encode())
            return {"ok": True}
        if op == "set":
            if req.get("image_id"):
                lab.image_id = req["image_id"]
            if req.get("forged"):
                lab.forged = req["forged"]
            if "bad_md5" in req:
                lab.bad_md5 = bool(req["bad_md5"])
            lab.httpd_log(f"set: forged={lab.forged} image_id={lab.image_id} bad_md5={lab.bad_md5}")
            return {"ok": True, "forged": lab.forged, "image_id": lab.image_id, "bad_md5": lab.bad_md5}
        if op == "log":
            lines = open(os.path.join(a.out, "httpd.log"), encoding="latin1").read().splitlines()
            return {"log": "\n".join(lines[-int(req.get("n", 40)):])}
        if op == "ping":
            return {"pong": True, "qemu_running": vm.poll() is None}
        if op == "stop":
            lab.stop_evt.set()
            return {"stopping": True}
        return {"error": "unknown op"}

    srv_ctl = socket.socket(socket.AF_UNIX)
    p = os.path.join(a.work, "ctl.sock")
    if os.path.exists(p):
        os.unlink(p)
    srv_ctl.bind(p)
    srv_ctl.listen(4)

    def ctl_server():
        srv_ctl.settimeout(1.0)
        while not lab.stop_evt.is_set():
            try:
                c, _ = srv_ctl.accept()
            except socket.timeout:
                continue
            with c:
                c.settimeout(120)
                try:
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = c.recv(1 << 20)
                        if not chunk:
                            break
                        data += chunk
                    resp = ctl(json.loads(data.decode("utf-8"))) if data else {"error": "empty"}
                except Exception as e:  # report, never die
                    resp = {"error": repr(e)}
                c.sendall(json.dumps(resp).encode("utf-8", "replace") + b"\n")

    threading.Thread(target=ctl_server, daemon=True).start()

    def finish(*_):
        lab.stop_evt.set()
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(10)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        lab.httpd_log(f"qemu exited rc={vm.returncode} {time.strftime('%H:%M:%S')}")
        srv.shutdown()
        os._exit(0)

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, finish)
    deadline = time.time() + a.ttl
    while vm.poll() is None and not lab.stop_evt.is_set() and time.time() < deadline:
        time.sleep(0.5)
    finish()


if __name__ == "__main__":
    main()
