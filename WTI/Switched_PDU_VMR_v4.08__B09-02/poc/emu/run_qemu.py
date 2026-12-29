#!/usr/bin/env python3
"""B09-02 PoC, Level 1 (full-system QEMU): boot the vendor rootfs and collect the lab output.

usage: python3 -I run_qemu.py <work_dir> <out_dir> [timeout_s]

One bounded VM: qemu-system-arm -M virt (TCG), Debian armmp kernel, the lab initramfs built by
build_initramfs.py, QEMU user-mode networking with restrict=on and only guest TCP/80 forwarded to a
random 127.0.0.1 port, a PCI bridge with five serial ports without backends (the vendor start-up
script reads the port count: without them it stops at the login prompt instead of starting
/bin/server).  The script polls the serial console file; when the guest reports its web server it
sends two unauthenticated HTTP requests (GET / and POST /cgi-bin/getfile); when the guest prints
"===B09-02 DONE===" (or on timeout) the VM is terminated.  No host disk or real MTD device is
attached.
"""
import json
import pathlib
import shlex
import signal
import socket
import subprocess as sp
import sys
import time

W = pathlib.Path(sys.argv[1]).resolve()
D = pathlib.Path(sys.argv[2]).resolve()
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 420
D.mkdir(parents=True, exist_ok=True)
KERNEL = pathlib.Path.home() / "datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
IP = "192.168.168.168"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
url = f"http://127.0.0.1:{port}/"
args = ["qemu-system-arm", "-name", "B09-02-lab", "-M", "virt,highmem=off", "-cpu", "cortex-a15",
        "-smp", "2", "-m", "1024M", "-accel", "tcg", "-nodefaults", "-display", "none",
        "-monitor", "none", "-no-reboot", "-kernel", str(KERNEL), "-initrd", str(W / "boot.cpio.gz"),
        "-append", "console=ttyAMA0,115200 rdinit=/lab/init loglevel=4 panic=2 net.ifnames=0",
        "-serial", "file:" + str(D / "console.log"), "-device", "virtio-rng-device",
        "-netdev", f"user,id=lan,restrict=on,net=192.168.168.0/24,host=192.168.168.2,dhcpstart={IP},"
                   f"hostfwd=tcp:127.0.0.1:{port}-{IP}:80",
        "-device", "virtio-net-device,netdev=lan,mac=52:54:00:09:02:01",
        "-device", "pci-bridge,id=labpci,chassis_nr=1"]
for i in range(5):
    args += ["-chardev", f"null,id=tty{i}", "-device", f"pci-serial,chardev=tty{i},bus=labpci,addr={i + 1}"]
args += ["-pidfile", str(W / "lab.pid")]
(D / "qemu.command").write_text(shlex.join(args) + "\n")


def stop(signum, frame):
    raise SystemExit(128 + signum)


for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, stop)
log = D / "console.log"
meta = {"start": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "url": url, "host_port": port,
        "guest": IP + ":80", "probes": []}
start = time.monotonic()
httpd_done = False
with (D / "qemu.stderr").open("wb") as err:
    vm = sp.Popen(args, cwd=W, stdin=sp.DEVNULL, stdout=err, stderr=sp.STDOUT)
    meta["pid"] = vm.pid
    print("started qemu pid", vm.pid, url, flush=True)
    try:
        meta["end_reason"] = "timeout"
        while time.monotonic() - start < LIMIT:
            data = log.read_bytes() if log.exists() else b""
            if vm.poll() is not None:
                meta["end_reason"] = "qemu exited"
                break
            if b"Kernel panic" in data:
                meta["end_reason"] = "guest panic"
                break
            if not httpd_done and b"===B09-02 HTTPD UP===" in data:
                httpd_done = True
                for name, method, path in (("get-root", "GET", "/"), ("post-getfile", "POST", "/cgi-bin/getfile")):
                    curl = ["curl", "-q", "--noproxy", "*", "-sS", "-i", "--http1.1", "--max-time", "6",
                            "--connect-timeout", "3", "-H", "Host: " + IP, "-H", "Connection: close",
                            "-X", method, url.rstrip("/") + path]
                    r = sp.run(curl, stdout=sp.PIPE, stderr=sp.PIPE, timeout=10)
                    (D / f"curl-{name}.raw").write_bytes(r.stdout)
                    (D / f"curl-{name}.stderr").write_bytes(r.stderr)
                    head = r.stdout.partition(b"\r\n")[0][:80].decode("latin1")
                    meta["probes"].append({"probe": name, "curl_exit": r.returncode,
                                           "bytes": len(r.stdout), "status": head})
                    print(meta["probes"][-1], flush=True)
            if b"===B09-02 DONE===" in data:
                meta["end_reason"] = "observations complete"
                break
            time.sleep(0.5)
    finally:
        for sig in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(sig, signal.SIG_IGN)
        if vm.poll() is None:
            vm.terminate()
        try:
            vm.wait(timeout=10)
        except sp.TimeoutExpired:
            vm.kill()
            vm.wait()
        meta.update(elapsed=round(time.monotonic() - start, 1), qemu_return=vm.returncode,
                    stop=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        (D / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
        print("stopped", json.dumps(meta), flush=True)
