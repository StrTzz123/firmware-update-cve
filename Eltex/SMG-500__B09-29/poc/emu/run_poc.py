#!/usr/bin/env python3
"""B09-29 PoC driver: two boots of the vendor kernel/initrd on qemu-system-aarch64 virt against ONE emulated eMMC.

boot 1 (initrd poc.gz):    the guest hook runs the unmodified vendor /usr/local/scripts/test_firmware on the forged
                           packages, then reboots (-no-reboot makes QEMU exit).
boot 2 (initrd verify.gz): same disk overlay, the hook reads what the forged update left behind.
usage: run_poc.py <labdir> <outdir> [boot1_timeout] [boot2_timeout]
"""
import os, shlex, signal, subprocess, sys, time
from pathlib import Path

lab, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
t1 = int(sys.argv[3]) if len(sys.argv) > 3 else 330
t2 = int(sys.argv[4]) if len(sys.argv) > 4 else 170
out.mkdir(parents=True, exist_ok=False)
others = [l for l in subprocess.run(["pgrep", "-a", "qemu-system"], capture_output=True, text=True).stdout.splitlines()
          if "B09-29" in l]
if others:
    sys.exit("another B09-29 QEMU is active: " + others[0][:120])
overlay = out / "overlay.qcow2"
subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw", "-b", str(lab / "media.raw"), str(overlay)], check=True)
OPTS = ("console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 ramdisk_size=131072 "
        "panic=1 initcall_blacklist=device_init_module,pcmex_init_module init=/verify-init")


def boot(name, initrd, timeout, done_marker):
    d = out / name
    d.mkdir()
    net = "user,id=web,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1"
    aux = "user,id=aux,restrict=on,ipv6=off,net=10.0.5.0/24"
    args = ["qemu-system-aarch64", "-name", "B09-29-poc-" + name, "-machine", "virt,highmem=off,gic-version=2",
            "-cpu", "cortex-a72", "-accel", "tcg", "-smp", "2", "-m", "1024M", "-nodefaults", "-no-reboot",
            "-display", "none", "-monitor", "none",
            "-serial", "file:" + str(d / "console.log"),
            "-chardev", "file,id=status,path=" + str(d / "observer.log"),
            "-device", "virtio-serial-device", "-device", "virtconsole,chardev=status",
            "-kernel", str(lab / "image/smg500_kernel"), "-initrd", str(lab / initrd), "-append", OPTS,
            "-drive", f"file={overlay},if=none,format=qcow2,id=media", "-device", "virtio-blk-device,drive=media",
            # Linux 4.4 on virt enumerates the virtio-mmio devices in reverse order: 'aux' first, then 'web' = eth0
            "-netdev", aux, "-device", "virtio-net-device,netdev=aux,mac=52:54:00:09:29:02",
            "-netdev", net, "-device", "virtio-net-device,netdev=web,mac=52:54:00:09:29:01"]
    (d / "qemu.cmd").write_text(shlex.join(args) + "\n")
    start = time.monotonic()
    with open(d / "qemu.log", "wb") as f:
        vm = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
        print(time.strftime("%T"), f"[{name}] qemu pid {vm.pid}", flush=True)
        try:
            while vm.poll() is None and time.monotonic() - start < timeout:
                p = d / "observer.log"
                if p.is_file() and done_marker.encode() in p.read_bytes():
                    break
                time.sleep(1)
        finally:
            reason = "guest reboot / exit" if vm.poll() is not None else "marker seen" if time.monotonic() - start < timeout else "timeout"
            if vm.poll() is None:
                vm.terminate()
                try:
                    vm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vm.kill(); vm.wait()
            print(time.strftime("%T"), f"[{name}] closed after {time.monotonic() - start:.1f}s ({reason}), qemu exit {vm.returncode}", flush=True)
    (d / "duration.txt").write_text(f"{reason}\n{time.monotonic() - start:.1f}s\n")


boot("boot1", "poc.gz", t1, "@@ never-matches (boot 1 ends with the guest reboot)")
boot("boot2", "verify.gz", t2, "@@ === done ===")
left = [l for l in subprocess.run(["pgrep", "-a", "qemu-system"], capture_output=True, text=True).stdout.splitlines() if "B09-29" in l]
print("B09-29 QEMU processes left:", left or "none")
