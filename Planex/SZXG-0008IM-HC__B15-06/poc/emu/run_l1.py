#!/usr/bin/env python3
"""B15-06 Level-1 emulation: boot the Planex firmware userland in qemu-system-mips (Malta) and run the PoC.

The vendor kernel (Realtek switch SoC, 3.18.24) cannot run on the Malta machine, so the firmware's
own initramfs (verbatim, including its device nodes) is booted with the Debian mipseb Malta kernel
and a small add-on archive under /lab (NIC drivers, a bind-mount observer, the PoC script and the
MTD stand-in shim). Everything else - /init, /etc/rc, busybox, boa, handler, libsal - is the
vendor's unmodified code from the firmware image.

usage: run_l1.py <workdir> <outcloud_dir> [--forged <evil.bix>]     (workdir layout: see README)
"""
import glob, hashlib, lzma, os, shlex, socket, struct, subprocess as sp, sys, threading, time, zlib

W, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
FORGED = sys.argv[sys.argv.index("--forged") + 1] if "--forged" in sys.argv else None
ROOTFS = os.path.join(W, "x", "rootfs")
KERNEL = os.path.expanduser("~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta")
MODS = os.path.expanduser("~/datasets/kernels/mipseb/modules")
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, PATH=os.path.expanduser("~/.conda/envs/iotverify/bin:") + os.environ["PATH"])


def sh(cmd, cwd=None, stdin=None):
    return sp.run(cmd, cwd=cwd, stdin=stdin, stdout=sp.PIPE, stderr=sp.STDOUT, env=ENV, check=True).stdout


def build_initramfs():
    lab = os.path.join(W, "overlay", "lab")
    sp.run(["rm", "-rf", os.path.join(W, "overlay")], check=True)
    os.makedirs(lab)
    for src, dst in (("lab-init.sh", "init"), ("lab-observe.sh", "observe"), ("poc.sh", "poc.sh")):
        open(os.path.join(lab, dst), "wb").write(open(os.path.join(HERE, src), "rb").read())
        os.chmod(os.path.join(lab, dst), 0o755)                    # rdinit must be executable
    for f in ("mii.ko", "pcnet32.ko"):
        sp.run(["cp", os.path.join(MODS, f), lab], check=True)
    sp.run(["cp", os.path.join(W, "mtdshim.so"), lab], check=True)
    for d in ("sqfs", "modsqfs"):                                  # pre-expanded SquashFS trees (bind-mounted by the observer)
        sp.run(["cp", "-a", os.path.join(ROOTFS, d), lab], check=True)
    os.makedirs(os.path.join(W, "overlay", "usr", "bin"))
    sp.run(["cp", os.path.join(HERE, "tftp-log-wrapper.sh"), os.path.join(W, "overlay", "usr", "bin", "tftp")], check=True)
    base = open(os.path.join(W, "x", "initramfs.cpio"), "rb").read()
    note = "vendor initramfs"
    if FORGED:                                                      # boot the userland carried by the forged image instead
        bix = open(FORGED, "rb").read()
        kernel = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(bix[64:])
        base = zlib.decompressobj(31).decompress(kernel[0x4872D8:])
        note = "initramfs taken from %s" % os.path.basename(FORGED)
    listing = sh(["sh", "-c", "find lab usr -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet"], cwd=os.path.join(W, "overlay"))
    blob = base + listing
    open(os.path.join(W, "malta.cpio"), "wb").write(blob)
    sp.run(["gzip", "-1nf", os.path.join(W, "malta.cpio")], check=True, env=ENV)
    print("[initramfs] %s: %d bytes + /lab add-on %d bytes (sha256 %s) -> malta.cpio.gz %d bytes" % (
        note, len(base), len(listing), hashlib.sha256(blob).hexdigest()[:16:], os.path.getsize(os.path.join(W, "malta.cpio.gz"))), flush=True)


def http_get(port, path):
    with socket.create_connection(("127.0.0.1", port), timeout=8) as s:
        s.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n" % path).encode())
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    return data


def main():
    os.makedirs(OUT, exist_ok=True)
    build_initramfs()
    with socket.socket() as s:                                      # free host port for 127.0.0.1:<port> -> guest :80
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    pidfile = os.path.join(W, "malta.pid")
    cmd = ["qemu-system-mips", "-M", "malta", "-cpu", "24Kf", "-m", "384", "-accel", "tcg", "-display", "none",
           "-monitor", "none", "-serial", "stdio", "-kernel", KERNEL, "-initrd", os.path.join(W, "malta.cpio.gz"),
           "-append", "console=ttyS0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7",
           "-nic", "user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80,tftp=%s" % (port, os.path.join(W, "tftp")),
           "-no-reboot", "-pidfile", pidfile]
    t0 = time.time()
    console = bytearray()
    log = open(os.path.join(OUT, "console.log"), "wb")
    err = open(os.path.join(OUT, "qemu.stderr"), "wb")
    with open(os.path.join(OUT, "run.txt"), "w") as run:
        run.write("%s  %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), shlex.join(cmd)))
        proc = sp.Popen(cmd, cwd=W, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=err)
        def reader():
            while True:
                chunk = proc.stdout.read1(4096)
                if not chunk:
                    break
                console.extend(chunk)
                log.write(chunk)
                log.flush()
        threading.Thread(target=reader, daemon=True).start()
        run.write("qemu pid %d, http://127.0.0.1:%d -> guest 10.0.2.15:80, slirp tftp root %s\n" % (proc.pid, port, os.path.join(W, "tftp")))
        for marker, limit in ((b"=== B15-06 PoC end", 330),):
            while proc.poll() is None and marker not in console and time.time() - t0 < limit \
                    and b"Run /sbin/init as init process" not in console:    # rdinit failed -> stop early
                time.sleep(1)
        for label, path in (("index", "/"), ("login", "/login.html")):
            if proc.poll() is None:
                try:
                    resp = http_get(port, path)
                except OSError as e:
                    resp = str(e).encode()
                open(os.path.join(OUT, "http_%s.txt" % label), "wb").write(resp)
                run.write("+%.1fs curl-equivalent GET %s -> %d bytes: %r\n" % (time.time() - t0, path, len(resp), resp.split(b"\r\n")[0]))
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        run.write("+%.1fs QEMU exit %s\n" % (time.time() - t0, proc.returncode))
    log.close()
    err.close()
    for m in (b"=== B15-06 lab init", b"=== B15-06 observer", b"=== B15-06 PoC begin", b"=== B15-06 PoC end", b"[[FORGED FIRMWARE MARKER]]"):
        print("[marker] %-32r found=%s" % (m, m in console))
    print("[console] %d bytes saved to console.log; total %.1fs" % (len(console), time.time() - t0))


if __name__ == "__main__":
    main()
