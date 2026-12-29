#!/usr/bin/env python3
"""Full-system replay of the Raritan PX vendor userland with UDP/623 forwarded.

Reuses the Codex lab runtime kept in emulation_evidence/ (self-built Linux
6.6.166 zImage + Debian armel BusyBox + guest-init.sh + serial.go), boots the
unmodified vendor /bin/init from a RAM initramfs on QEMU virt, forwards guest
UDP/623 (RMCP/IPMI) to a 127.0.0.1 port and runs rmcp_probe.py against it.

usage: emu_vm_ipmi.py <PX-1.5.13-11595.zip> <work_dir> <out_dir> [seconds]
All writes go to work_dir/out_dir (pass paths under report_dir/_work).
One QEMU at a time; the VM is terminated in `finally`.
"""
import os, pathlib, re, shlex, shutil, signal, socket, struct, subprocess, sys, tarfile, time, zlib

HOME = pathlib.Path.home()
HERE = pathlib.Path(__file__).resolve().parent
R = HERE.parent
E = R / "emulation_evidence"
PY = HOME / ".conda/envs/iotverify/bin/python"
fw, W, O = (pathlib.Path(a).resolve() for a in sys.argv[1:4])
SECONDS = int(sys.argv[4]) if len(sys.argv) > 4 else 80
GUEST = "192.168.77.10"
W.mkdir(parents=True, exist_ok=True)
O.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, PATH="%s/.local/go/bin:%s/.conda/envs/iotverify/bin:%s" % (HOME, HOME, os.environ["PATH"]),
           PYTHONDONTWRITEBYTECODE="1")


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg
    print(line, flush=True)
    with (O / "run.log").open("a") as f:
        f.write(line + "\n")


def run(cmd, use_env=None, **kw):
    r = subprocess.run(cmd, env=use_env or env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if r.returncode != 0:
        raise SystemExit("command failed (%d): %s\n%s" % (r.returncode, shlex.join(cmd), r.stdout.decode(errors="replace")))
    return r.stdout


def interrupted(n, frame):
    raise SystemExit(128 + n)


for n in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
    signal.signal(n, interrupted)

# 1. verify the cached runtime and unpack the original sample (stdlib only)
run(["sha256sum", "-c", "SHA256SUMS"], cwd=E / "runtime")
if not (W / "payload.tar").exists():
    run([str(PY), "-I", str(HERE / "extract.py"), str(fw), str(W)])

# 2. build the guest initramfs exactly like the Codex replay (pack.sh + model.py)
stage = W / "stage"
if stage.exists():
    shutil.rmtree(stage)
stage.mkdir()
run(["tar", "--no-same-owner", "--no-same-permissions", "-xf", str(W / "payload.tar"), "-C", str(stage)])
for d in ("lab", "dev/pts", "flashdisk/config", "flashdisk/oem"):
    (stage / d).mkdir(parents=True, exist_ok=True)
run(["dpkg-deb", "-x", str(E / "runtime/busybox.deb"), str(W / "bb")])
shutil.copy(W / "bb/bin/busybox", stage / "lab/busybox")
genv = dict(env, TMPDIR=str(W / "tmp"), HOME=str(W), GOCACHE=str(W / "cache/go"), GOPATH=str(W / "go"),
            GOENV="off", GOTELEMETRY="off", CGO_ENABLED="0", GOOS="linux", GOARCH="arm", GOARM="7")
(W / "tmp").mkdir(exist_ok=True)
run(["go", "build", "-p", "4", "-trimpath", "-ldflags=-s -w", "-o", str(W / "serial"), str(E / "serial.go")], use_env=genv)
shutil.copy(W / "serial", stage / "lab/serial")
if (W / "rmcpprobe").exists():
    shutil.copy(W / "rmcpprobe", stage / "lab/rmcpprobe")
    (stage / "lab/rmcpprobe").chmod(0o755)
shutil.copy(sys.argv[5] if len(sys.argv) > 5 else E / "guest-init.sh", stage / "lab/start")
(stage / "lab/start").chmod(0o755)
os.symlink("flashdisk/config", stage / "config")
os.symlink("flashdisk/oem", stage / "oem")
(stage / "flashdisk/config/!config").touch()
fstab = (stage / "etc/fstab").read_text()
assert re.search(r"^tmpfs\s+/tmp\s+.*size=2M", fstab, re.M)
(stage / "etc/fstab").write_text(re.sub(r"(^tmpfs\s+/tmp\s+\S+\s+.*size=)2M", r"\g<1>16M", fstab, flags=re.M))
dev = (stage / "etc/devices").read_text()
new, n1 = re.subn(r"^.*\s+mtd1$", "L  root  root  /lab/mtd1  mtd1", dev, flags=re.M)
new, n2 = re.subn(r"^.*\s+rtc$", "L  root  root  /lab/rtc  rtc", new, flags=re.M)
assert n1 == 1 and n2 == 1, (n1, n2)
(stage / "etc/devices").write_text(new)
img = (W / "image.bin").read_bytes()
assert img[0x40130:0x4013E] == b"LARA partition"
e = img[0x3F930:0x40130]
assert len(e) == 2048 and struct.unpack("<I", e[:4])[0] == zlib.crc32(e[4:])
raw = e[4:].split(b"\0\0", 1)[0] + b"\0"
keys = [v.split(b"=")[0] for v in raw.split(b"\0") if v]
assert not set(keys) & {b"model", b"ethaddr", b"serial#"}
extra = b"model=DPXR8-15\0ethaddr=52:54:00:13:02:01\0serial#=LABB13020001\0\0"
body = (raw + extra).ljust(2044, b"\0")
(stage / "lab/mtd1").write_bytes(b"\xff" * (0x40000 - 2048) + struct.pack("<I", zlib.crc32(body)) + body)
run(["bash", "-c", "find . -print0 | sort -z | cpio --quiet --null -o -H newc --owner=0:0 | gzip -1n > " + shlex.quote(str(W / "ramfs.gz"))], cwd=stage)
log("initramfs ready: %d bytes" % (W / "ramfs.gz").stat().st_size)

# 3. boot QEMU virt with guest UDP/623 forwarded to a loopback port
with socket.socket() as so:
    so.bind(("127.0.0.1", 0))
    uport = so.getsockname()[1]
cmd = ["qemu-system-arm", "-display", "none", "-monitor", "none", "-nodefaults", "-no-reboot", "-accel", "tcg",
       "-smp", "1", "-serial", "stdio", "-pidfile", str(W / "qemu.pid"), "-initrd", str(W / "ramfs.gz"),
       "-M", "virt,highmem=off", "-cpu", "cortex-a15", "-m", "512M", "-kernel", str(E / "runtime/zImage"),
       "-append", "console=ttyAMA0,115200 rdinit=/lab/start loglevel=7 panic=-1 net.ifnames=0",
       "-netdev", "user,id=local,restrict=on,net=192.168.77.0/24,host=192.168.77.2,dhcpstart=192.168.77.10,"
       "hostfwd=udp:127.0.0.1:%d-%s:623" % (uport, GUEST),
       "-device", "virtio-net-device,netdev=local,mac=52:54:00:13:02:01",
       "-object", "rng-random,filename=/dev/urandom,id=rng0", "-device", "virtio-rng-device,rng=rng0"]
log(shlex.join(cmd))
start = time.monotonic()
proc = None
try:
    with (O / "console.log").open("wb") as serial, (O / "qemu.stderr").open("wb") as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=serial, stderr=err)
        log("pid=%d udp 127.0.0.1:%d -> guest %s:623" % (proc.pid, uport, GUEST))
        while proc.poll() is None and time.monotonic() - start < 50:
            time.sleep(0.25)
        if proc.poll() is None:
            with (O / "ipmi_transcript.txt").open("wb") as f:
                pr = subprocess.Popen([str(PY), "-I", "-u", str(HERE / "rmcp_probe.py"), "127.0.0.1", str(uport), "--full"],
                                      env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
                try:
                    pr.wait(timeout=SECONDS - 60)
                    log("t+%.0fs RMCP+/IPMI probe finished rc=%d -> ipmi_transcript.txt" % (time.monotonic() - start, pr.returncode))
                except subprocess.TimeoutExpired:
                    pr.terminate()
                    pr.wait()
                    log("probe budget exhausted, terminated; partial transcript kept in ipmi_transcript.txt")
        while proc.poll() is None and time.monotonic() - start < SECONDS:
            time.sleep(0.25)
finally:
    if proc is not None and proc.poll() is None:
        log("observation deadline, terminating own QEMU pid=%d" % proc.pid)
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    log("qemu exit=%s elapsed=%.1fs" % (getattr(proc, "returncode", None), time.monotonic() - start))
s = (O / "console.log").read_bytes()
chunks = re.findall(rb"== lab: netstat ==.*?== lab: end netstat ==[^\n]*\n", s, flags=re.S)
(O / "netstat.txt").write_bytes(b"".join(chunks))
for pat in (rb"INIT: Entering runlevel[^\n]*", rb"e-RIC server started[^\n]*", rb"starting network listener[^\n]*"):
    m = re.findall(pat, s)
    log("console: %s" % (m[-1].decode(errors="replace") if m else "NOT FOUND: %r" % pat))
left = subprocess.run(["pgrep", "-a", "qemu-system"], stdout=subprocess.PIPE).stdout.decode()
log("remaining qemu-system processes: %d (own slug matches: %d)" % (len(left.splitlines()), left.count("Dominion_PX__B13-02")))
