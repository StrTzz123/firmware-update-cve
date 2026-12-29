#!/usr/bin/env python3
"""Drive one full-system QEMU VM through its serial console (lab driver, no vendor logic).

  vmctl.py start <lab_dir> <initrd> <slug>     launch qemu-system-arm (virt, TCG), detached
  vmctl.py send  <lab_dir> "<shell line>" [wait_s]   type a line, print new console output
  vmctl.py log   <lab_dir> [n]                print the last n lines of the console log
  vmctl.py stop  <lab_dir>                    terminate the VM, report leftovers

The guest is 192.168.0.1/24 behind `restrict=on` slirp; only host loopback ports are forwarded
(written to <lab_dir>/vm/ports).  The console is a loopback-only TCP chardev logged to console.log.
"""
import os, sys, socket, subprocess, time, json, signal, pathlib, threading

QEMU = "qemu-system-arm"
KERNEL = os.path.expanduser("~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp")

def vm_dir(lab):
    d = pathlib.Path(lab) / "vm"
    d.mkdir(exist_ok=True)
    return d

def free_ports(n):
    socks, out = [], []
    for _ in range(n):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); socks.append(s); out.append(s.getsockname()[1])
    for s in socks:
        s.close()
    return out

def serial_daemon(port, logfile, fifo, pidfile):
    """Hold the serial TCP connection for the VM's lifetime: log everything, forward FIFO lines."""
    for _ in range(100):
        try:
            s = socket.create_connection(("127.0.0.1", port))
            break
        except OSError:
            time.sleep(0.1)
    else:
        sys.exit("serial port never appeared")
    log = open(logfile, "ab", buffering=0)
    def reader():
        while True:
            d = s.recv(4096)
            if not d:
                break
            log.write(d)
    threading.Thread(target=reader, daemon=True).start()
    while True:
        with open(fifo, "rb") as f:
            for line in f:
                if line.strip() == b"__quit__":
                    os._exit(0)
                s.sendall(line if line.endswith(b"\n") else line + b"\n")

def start(lab, initrd, slug):
    d = vm_dir(lab)
    if (d / "qemu.pid").exists() and pathlib.Path("/proc/%s" % (d / "qemu.pid").read_text().strip()).exists():
        sys.exit("VM already running (pid %s)" % (d / "qemu.pid").read_text().strip())
    ser, http, https = free_ports(3)
    net = ("user,id=labnet,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,"
           "hostfwd=tcp:127.0.0.1:%d-192.168.0.1:80,hostfwd=tcp:127.0.0.1:%d-192.168.0.1:443" % (http, https))
    cmd = [QEMU, "-name", slug, "-no-user-config", "-machine", "virt", "-cpu", "cortex-a15", "-accel", "tcg",
           "-m", "512M", "-smp", "1", "-nodefaults", "-display", "none", "-monitor", "none",
           "-serial", "tcp:127.0.0.1:%d,server=on,wait=off" % ser, "-no-reboot",
           "-kernel", KERNEL, "-initrd", os.path.abspath(initrd),
           "-append", "console=ttyAMA0,115200 rdinit=/init panic=-1",
           "-netdev", net, "-device", "virtio-net-device,netdev=labnet",
           "-pidfile", str(d / "qemu.pid")]
    log = open(d / "console.log", "wb")
    log.close()
    fifo = str(d / "in.fifo")
    if not os.path.exists(fifo):
        os.mkfifo(fifo)
    # serial daemon first (it retries until QEMU listens)
    dp = subprocess.Popen([sys.executable, __file__, "_daemon", str(ser), str(d / "console.log"), fifo],
                          stdout=subprocess.DEVNULL, stderr=open(d / "seriald.err", "wb"), start_new_session=True)
    (d / "seriald.pid").write_text(str(dp.pid))
    qp = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=open(d / "qemu.err", "wb"), start_new_session=True)
    (d / "qemu.cmd").write_text(" ".join(cmd) + "\n")
    (d / "ports").write_text(json.dumps({"serial": ser, "http": http, "https": https}))
    print("qemu pid %d, host ports http=%d https=%d (loopback), log %s" % (qp.pid, http, https, d / "console.log"))

def send(lab, line, wait=3.0):
    d = vm_dir(lab)
    logp = d / "console.log"
    before = logp.stat().st_size if logp.exists() else 0
    with open(d / "in.fifo", "wb") as f:
        f.write(line.encode() + b"\n")
    time.sleep(wait)
    with open(logp, "rb") as f:
        f.seek(before)
        sys.stdout.write(f.read().decode("latin1").replace("\r", ""))

def stop(lab):
    d = vm_dir(lab)
    rc = 0
    for name in ("seriald", "qemu"):
        p = d / (name + ".pid")
        if not p.exists():
            continue
        pid = int(p.read_text().strip() or 0)
        try:
            if pid and pathlib.Path("/proc/%d" % pid).exists():
                os.kill(pid, signal.SIGTERM)
                for _ in range(50):
                    if not pathlib.Path("/proc/%d" % pid).exists():
                        break
                    time.sleep(0.2)
                if pathlib.Path("/proc/%d" % pid).exists():
                    os.kill(pid, signal.SIGKILL)
            print("%s pid %d stopped" % (name, pid))
        except (ValueError, ProcessLookupError, PermissionError) as e:
            print("%s pid %s: %s" % (name, pid, e))
            rc = 1
        p.unlink()
    left = subprocess.run(["pgrep", "-a", "qemu-system"], stdout=subprocess.PIPE).stdout.decode()
    mine = [l for l in left.splitlines() if "vm/qemu.pid" in l]
    print("leftover qemu for this lab: %d" % len(mine))
    return rc

def tail(lab, n=40):
    d = vm_dir(lab)
    lines = (d / "console.log").read_bytes().decode("latin1").replace("\r", "").splitlines()
    for l in lines[-n:]:
        print(l[:220])

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "_daemon":
        serial_daemon(int(a[1]), a[2], a[3], None)
    elif a[0] == "start":
        start(a[1], a[2], a[3])
    elif a[0] == "send":
        send(a[1], a[2], float(a[3]) if len(a) > 3 else 3.0)
    elif a[0] == "log":
        tail(a[1], int(a[2]) if len(a) > 2 else 40)
    elif a[0] == "stop":
        sys.exit(stop(a[1]))
    else:
        sys.exit(__doc__)
