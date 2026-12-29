#!/usr/bin/env python3
"""Drive one bounded, network-isolated ARM VM that boots the unmodified BAS-IP
AV-02D userland, and relay command files to the lab shell inside the guest.

    python3 -I run_vm.py --work <W> --out <OUTDIR> [--max 1500]

* <W> holds boot.cpio.gz / rootfs from build_guest.sh (the data disk and the
  pid file are created there too).
* Command queue: drop a file <OUTDIR>/queue/<name>.cmd containing shell lines
  (first line may be `# timeout=<sec>`); the transcript is written to
  <OUTDIR>/queue/<name>.out and the .cmd file is removed.  A file named
  `poweroff.cmd` ends the VM.
* The VM is started with `restrict=on` (no outbound network at all); only
  127.0.0.1:<port> -> guest:80 (vendor web) and -> guest:5555 (lab shell) are
  forwarded. The guest powers itself off after 45 min (init.sh) or --max.
"""
import argparse, datetime, json, os, pathlib, shlex, socket, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--max", type=int, default=1500)
a = ap.parse_args()
W = pathlib.Path(a.work).resolve()
OUT = pathlib.Path(a.out).resolve()
OUT.mkdir(parents=True, exist_ok=True)
Q = OUT / "queue"
Q.mkdir(exist_ok=True)
(OUT / "qemu-command.txt").write_text(pathlib.Path(sys.argv[0]).name + " " + " ".join(sys.argv[1:]) + "\n")


def log(msg):
    line = f"{datetime.datetime.now().astimezone().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with open(OUT / "vm.log", "a") as f:
        f.write(line + "\n")


def my_qemu():
    r = subprocess.run(["pgrep", "-a", "qemu-system"], capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if str(W) + "/" in l]


left = my_qemu()
assert not left, "another VM of this work dir is running: %r" % left

disk = W / "nandf.raw"
with open(disk, "wb") as d:
    d.truncate(192 * 1024 * 1024)
subprocess.run(["mkfs.ext4", "-q", "-F", "-L", "labdata", str(disk)], check=True)
# second virtio disk = stand-in for the NAND "system" partition /dev/block/nande
nande = W / "nande.raw"
with open(nande, "wb") as d:
    d.truncate(64 * 1024 * 1024)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


p80, p5555 = free_port(), free_port()
ip = "192.168.1.90"
kernel = pathlib.Path.home() / "datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
cmd = ["qemu-system-arm", "-M", "virt,highmem=off", "-cpu", "cortex-a15", "-smp", "2",
       "-m", "768M", "-accel", "tcg,thread=multi", "-display", "none", "-nodefaults",
       "-no-reboot", "-monitor", "none", "-kernel", str(kernel), "-initrd", str(W / "boot.cpio.gz"),
       "-append", "console=ttyAMA0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=-1 net.ifnames=0",
       "-pidfile", str(W / "vm.pid"), "-serial", "file:" + str(OUT / "console.log"),
       "-drive", f"if=none,id=nandf,format=raw,file={disk}", "-device", "virtio-blk-device,drive=nandf",
       "-drive", f"if=none,id=nande,format=raw,file={nande}", "-device", "virtio-blk-device,drive=nande",
       "-object", "rng-random,filename=/dev/urandom,id=rng", "-device", "virtio-rng-device,rng=rng",
       "-netdev", f"user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,"
       f"dhcpstart={ip},hostfwd=tcp:127.0.0.1:{p80}-{ip}:80,hostfwd=tcp:127.0.0.1:{p5555}-{ip}:5555",
       "-device", "virtio-net-device,netdev=n0,mac=52:54:00:02:09:15"]
(OUT / "qemu-command.txt").write_text(shlex.join(cmd) + "\n")
(OUT / "ports.json").write_text(json.dumps({"guest": ip, "80": p80, "5555": p5555}, indent=1) + "\n")

start = time.monotonic()
seen_shell = False
sh = None
buf = b""


def connect_lab():
    s = socket.create_connection(("127.0.0.1", p5555), timeout=10)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.settimeout(1.0)
    # wait until a no-op marker comes back
    s.sendall(b"echo @@HELLO\n")
    t0 = time.monotonic()
    acc = b""
    while time.monotonic() - t0 < 20:
        try:
            acc += s.recv(65536)
        except socket.timeout:
            pass
        if b"@@HELLO\r\n" in acc or b"@@HELLO\n" in acc:
            return s, acc
    s.close()
    raise RuntimeError("lab shell did not answer: %r" % acc)


def run_script(text, tmo):
    tag = "@@END_%d@@" % int(time.time() * 1000)
    sh.sendall(text.rstrip("\n").encode() + b"\n" + ("echo %s\n" % tag).encode())
    acc = b""
    t0 = time.monotonic()
    while time.monotonic() - t0 < tmo:
        try:
            chunk = sh.recv(65536)
            if not chunk:          # lab shell process died -> reconnect below
                raise ConnectionError("lab shell closed the connection")
            acc += chunk
        except socket.timeout:
            pass
        if tag.encode() in acc:
            break
    return acc, (time.monotonic() - t0) < tmo and tag.encode() in acc


vm = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=open(OUT / "qemu.log", "wb"),
                      stderr=subprocess.STDOUT)
log(f"qemu pid={vm.pid} web=127.0.0.1:{p80} lab=127.0.0.1:{p5555}")
exit_code = None
try:
    while vm.poll() is None and time.monotonic() - start < a.max:
        if not seen_shell:
            try:
                con = (OUT / "console.log").read_bytes()
            except OSError:
                con = b""
            if b"lab shell listening" in con:
                seen_shell = True
                time.sleep(2)
                try:
                    sh, hello = connect_lab()
                    log("lab shell connected")
                except Exception as e:  # noqa
                    log(f"lab connect failed: {e!r}")
                    seen_shell = False
        for cf in sorted(Q.glob("*.cmd")):
            if sh is None:
                log(f"no lab shell; dropping {cf.name}")
                cf.unlink()
                continue
            raw = cf.read_text()
            tmo = 120
            lines = raw.splitlines()
            if lines and lines[0].startswith("# timeout="):
                tmo = int(lines[0].split("=")[1])
                raw = "\n".join(lines[1:]) + "\n"
            stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            shown = raw if len(raw) <= 6000 else raw[:6000] + f"... [{len(raw) - 6000} more bytes]\n"
            head = f"\n===== {cf.stem} [{stamp}] =====\n$ {shown.rstrip()}\n"
            if cf.stem == "poweroff":
                sh.sendall(b"poweroff -f\n")
                (Q / "poweroff.out").write_text(head + "(poweroff -f sent)\n")
                cf.unlink()
                vm.wait(timeout=120)
                break
            try:
                out, ok = run_script(raw, tmo)
            except Exception as e:  # noqa
                out, ok = repr(e).encode(), False
                sh = None
                seen_shell = False
            text = out.decode("utf-8", "replace").replace("\r\n", "\n")
            if not ok:
                text += "\n[lab: TIMEOUT / no end marker]\n"
            (Q / (cf.stem + ".out")).write_text(head + text)
            log(f"{cf.stem}: {'ok' if ok else 'TIMEOUT'} ({len(out)} bytes)")
            cf.unlink()
            with open(OUT / "lab_session.txt", "a") as f:
                f.write(head + text + "\n")
        time.sleep(0.5)
finally:
    if vm.poll() is None:
        vm.terminate()
        try:
            vm.wait(timeout=10)
        except subprocess.TimeoutExpired:
            vm.kill()
            vm.wait()
    exit_code = vm.returncode
    log(f"QEMU exited rc={exit_code} elapsed={time.monotonic() - start:.2f}s")
    left = my_qemu()
    log(f"pgrep -a qemu-system (this work dir): {len(left)} left")
    (OUT / "done").write_text(f"rc={exit_code}\n")
