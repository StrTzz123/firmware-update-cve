#!/usr/bin/env python3
"""Boot the vendor WeOS 5.8.2 Dagger image once (TCG, vendor kernel + vendor rootfs) and run the PoC stage.

Same VM recipe as the Codex boot record (emulation_evidence/qemu.cmd), plus one read-only PoC disk (vdb)
and the PoC observer instead of observe-auto. The VM is always terminated on exit.
"""
import os, subprocess as sp, sys, signal, json, socket, time, shlex, datetime, re
from pathlib import Path

w = Path(sys.argv[1])            # .../_work
out = Path(sys.argv[2])          # output dir
tag = sys.argv[3] if len(sys.argv) > 3 else "poc"
out.mkdir(parents=True, exist_ok=True)
prefix = out / tag
prefix.mkdir(exist_ok=False)


def now():
    return datetime.datetime.now().astimezone().isoformat()


def onterm(*_):
    raise SystemExit(143)


signal.signal(signal.SIGTERM, onterm)
signal.signal(signal.SIGHUP, onterm)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
with socket.socket() as t:
    t.bind(("127.0.0.1", 0)); tls = t.getsockname()[1]

args = ["qemu-system-arm", "-name", "B10-10-" + tag, "-no-user-config", "-nodefaults", "-display", "none",
        "-monitor", "none", "-serial", "stdio", "-no-reboot", "-accel", "tcg", "-M", "virt,highmem=off",
        "-cpu", "cortex-a15", "-smp", "1", "-m", "512M",
        "-kernel", str(w / "sq/Dagger/boot/zImage"), "-initrd", str(w / "initrd.cpio.gz"), "-append",
        "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/lab-init panic=-1 "
        "mtdparts=0.flash:768k(Barebox),256k(BareboxEnv),56m(Linux_main),56m(Linux_backup),15m(Config) "
        "root=/dev/mtdblock2 rootfstype=squashfs ro -- mtd",
        "-netdev", f"user,id=n,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80,"
                   f"hostfwd=tcp:127.0.0.1:{tls}-10.0.2.15:443",
        "-device", "virtio-net-pci,netdev=n",
        "-drive", f"file={w}/flash.bin,if=none,readonly=on,format=raw,id=seed",
        "-device", "virtio-blk-pci,drive=seed,serial=LABSEED",
        ]
if os.environ.get("POC_NET", "0") == "1":
    # Attacker-run TFTP server: QEMU's user-network TFTP service rooted at the auditor's directory
    # (served at 10.0.2.2). restrict=on stays, so the guest can reach nothing but that fake server.
    args = [a.replace("user,id=n,", "user,id=n,tftp=" + str(w / "tftproot") + ",") for a in args]
(prefix / "qemu.cmd").write_text(shlex.join(args) + "\n")
log = prefix / "console.log"
stats = dict(tag=tag, start=now(), host_port=port, host_tls_port=tls, probes=[])
limit = int(os.environ.get("POC_TIMEOUT", "420"))


def probe(name, url, extra=()):
    curl = ["curl", "-q", "--noproxy", "*", "--http1.1", "--raw", "-i", "-sS", "--max-time", "8",
            "-H", "Host: 192.168.0.1", "-H", "Connection: close", *extra, url]
    (prefix / (name + ".cmd")).write_text(shlex.join(curl) + "\n")
    with (prefix / (name + ".txt")).open("wb") as resp:
        code = sp.call(curl, stdout=resp, stderr=sp.DEVNULL)
    body = (prefix / (name + ".txt")).read_bytes()
    status = body.partition(b"\r\n")[0].decode("latin1")
    rec = dict(name=name, url=url, curl_rc=code, status=status, bytes=len(body),
               loginform=b'class="loginform"' in body)
    stats["probes"].append(rec)
    return rec


done = False
with log.open("wb") as serial, (prefix / "qemu.stderr").open("wb") as err:
    vm = sp.Popen(args, cwd=str(w / "lab"), stdin=sp.DEVNULL, stdout=serial, stderr=err)
    stats["pid"] = vm.pid
    print("started", tag, vm.pid, port, tls, flush=True)
    probed = False
    try:
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if vm.poll() is not None:
                stats["stop"] = "guest exit"
                break
            raw = log.read_bytes()
            if not probed and b"=== B10-10 PoC [2]" in raw:
                probed = True
                probe("http-root", f"http://127.0.0.1:{port}/")
                r = probe("http-firmware-page", f"http://127.0.0.1:{port}/?action=firmware")
                print("probe", json.dumps(r), flush=True)
            if b"=== B10-10 POC DONE ===" in raw:
                stats["stop"] = "poc finished"
                done = True
                time.sleep(4)
                break
            time.sleep(0.5)
        else:
            stats["stop"] = "timeout"
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=8)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
        stats.update(exit=vm.returncode, finish=now())
        (prefix / "result.json").write_text(json.dumps(stats, indent=2) + "\n")
        print(json.dumps(stats, indent=1), flush=True)
print("done" if done else "NOT DONE")
