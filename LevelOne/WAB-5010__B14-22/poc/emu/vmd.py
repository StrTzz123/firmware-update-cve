#!/usr/bin/env python3
"""vmd.py <work_dir> <log_dir> -- single-VM driver for the B14-22 (LevelOne WAB-5010) emulation.

Run inside the bwrap network namespace (see run_vm.sh). Starts ONE qemu-system-mips with the vendor
rootfs as initramfs, logs ttyS0 to <log_dir>/console.log and ttyS1 to <log_dir>/serial.log, and serves
line-delimited JSON requests on <work_dir>/ctl.sock:

  {"op":"wait_ready","timeout":150}            wait for the next "@@READY" of the guest observer (/lab/observe)
  {"op":"serial","line":"<cmd>","timeout":30}  run one command in the guest through ttyS1, return its output
  {"op":"sh","cmd":"<cmd>","timeout":60}       run a host-side command in the same network namespace (cwd=log_dir)
  {"op":"status"}                              driver state
  {"op":"stop"}                                terminate QEMU and exit

The emulated NIC is "restrict=on" and the whole process tree sits in a private network namespace,
so the vendor daemons in the guest can reach nothing outside the namespace (no route, loopback only).
"""
import json
import os
import re
import shlex
import signal
import socket
import subprocess as sp
import sys
import threading
import time

W, O = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
KERNEL = os.path.expanduser("~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta")
PORT = 18150        # hostfwd 127.0.0.1:18150 -> guest 192.168.188.253:80 (HTTP)
SNMP_PORT = 1161    # hostfwd 127.0.0.1:1161  -> guest 192.168.188.253:161 (SNMP)
# No slirp "restrict=on": under restrict slirp drops the agent's UDP replies to the host-forwarded SNMP
# socket (only DHCP/DNS/TFTP reach the host), so the first attempt got no answer. The guest is still
# confined to the private bwrap network namespace, which has nothing but 127.0.0.1.
# The slirp "host" address is set to 192.168.188.1 = the AC_IP_ADDRESS default of the firmware
# (etc/config/systemconf/config/lan.conf), so the built-in TFTP server answers the download request
# that the vendor snmpd sends to the AC address after the SNMP SET.
MAXRUN = 2400  # seconds; the VM is terminated after this whatever happened

t0 = time.time()
buf = ""           # everything received from ttyS1
ready_count = 0
ready_consumed = 0
cond = threading.Condition()
slock = threading.Lock()
state = {"qemu_exit": None}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def serial_io(sock):
    global buf, ready_count
    with open(os.path.join(O, "serial.log"), "ab") as f:
        while True:
            try:
                data = sock.recv(4096)
            except OSError:
                data = b""
            if not data:
                break
            with cond:
                text = data.decode("latin-1")
                ready_count += text.count("@@READY")
                buf += text
                cond.notify_all()
            stamp = time.strftime("%H:%M:%S.") + "%03d" % int((time.time() % 1) * 1000)
            f.write(("[%s] " % stamp).encode() + data)
            f.flush()


def qemu_cmd(pidfile, sock_path):
    return ["qemu-system-mips", "-M", "malta", "-cpu", "24Kf", "-m", "256", "-accel", "tcg",
            "-kernel", KERNEL, "-initrd", os.path.join(W, "initrd.cpio.gz"),
            "-append", "console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=0 loglevel=7",
            "-display", "none", "-monitor", "none",
            "-serial", "file:" + os.path.join(O, "console.log"),
            "-serial", "unix:" + sock_path + ",server=on,wait=off",
            "-nic", "user,model=pcnet,net=192.168.188.0/24,host=192.168.188.1,tftp=%s,hostfwd=tcp:127.0.0.1:%d-192.168.188.253:80,hostfwd=udp:127.0.0.1:%d-192.168.188.253:161"
            % (os.path.join(W, "tftp"), PORT, SNMP_PORT),
            "-pidfile", pidfile]


def handle(req, vm, serial_sock):
    global ready_consumed
    op = req.get("op")
    timeout = float(req.get("timeout", 60))
    if op == "status":
        return {"uptime_s": round(time.time() - t0, 1), "qemu_pid": vm.pid, "qemu_exit": state["qemu_exit"],
                "ready_count": ready_count, "serial_bytes": len(buf), "maxrun_s": MAXRUN}
    if op == "wait_ready":
        deadline = time.time() + timeout
        with cond:
            while ready_count <= ready_consumed:
                left = deadline - time.time()
                if left <= 0 or state["qemu_exit"] is not None:
                    break
                cond.wait(min(left, 1))
            if ready_count > ready_consumed:
                ready_consumed = ready_count
                return {"ok": True, "ready_count": ready_count}
        return {"ok": False, "ready_count": ready_count, "qemu_exit": state["qemu_exit"]}
    if op == "serial":
        line = req["line"]
        if len(line) > 900 or "\n" in line:
            return {"error": "line too long or multi-line"}
        with slock:
            with cond:
                mark = len(buf)
            serial_sock.sendall((line + "\n").encode("latin-1"))
            deadline = time.time() + timeout
            pat = re.compile(r"@@BEGIN ([^\n]*)\r?\n(.*?)\r?\n?@@END (\d+)", re.S)
            with cond:
                while True:
                    m = pat.search(buf, mark)
                    if m or time.time() > deadline or state["qemu_exit"] is not None:
                        break
                    cond.wait(0.5)
            if not m:
                return {"ok": False, "rc": None, "output": buf[mark:][-2000:], "qemu_exit": state["qemu_exit"]}
            out = m.group(2)
            # strip the tty CRs
            return {"ok": True, "rc": int(m.group(3)), "output": out.replace("\r", "")}
    if op == "sh":
        p = sp.run(["bash", "-c", req["cmd"]], cwd=O, stdout=sp.PIPE, stderr=sp.PIPE, timeout=timeout)
        return {"rc": p.returncode, "stdout": p.stdout.decode("latin-1"), "stderr": p.stderr.decode("latin-1")}
    if op == "stop":
        raise SystemExit(0)
    return {"error": "unknown op"}


def main():
    sock_path = os.path.join(W, "ttyS1.sock")
    ctl_path = os.path.join(W, "ctl.sock")
    for p in (sock_path, ctl_path):
        if os.path.exists(p):
            os.unlink(p)
    cmd = qemu_cmd(os.path.join(W, "vm.pid"), sock_path)
    log("launch:", shlex.join(cmd))
    err = open(os.path.join(O, "qemu.stderr.log"), "wb")
    vm = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=err, stderr=sp.STDOUT)
    log("QEMU pid", vm.pid)
    # connect to ttyS1
    serial_sock = None
    for _ in range(100):
        try:
            serial_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            serial_sock.connect(sock_path)
            break
        except OSError:
            serial_sock.close()
            serial_sock = None
            time.sleep(0.1)
    if serial_sock is None:
        log("cannot connect to ttyS1 socket")
        vm.kill()
        return 1
    threading.Thread(target=serial_io, args=(serial_sock,), daemon=True).start()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(ctl_path)
    server.listen(4)
    server.settimeout(1)
    log("control socket ready:", ctl_path)
    try:
        while True:
            if vm.poll() is not None:
                state["qemu_exit"] = vm.returncode
                log("QEMU exited by itself, rc", vm.returncode)
                break
            if time.time() - t0 > MAXRUN:
                log("MAXRUN reached")
                break
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            conn.settimeout(600)
            try:
                data = b""
                while not data.endswith(b"\n"):
                    chunk = conn.recv(1 << 16)
                    if not chunk:
                        break
                    data += chunk
                req = json.loads(data.decode("utf-8"))
                log("req:", json.dumps(req)[:300])
                resp = handle(req, vm, serial_sock)
            except SystemExit:
                conn.sendall((json.dumps({"ok": True, "stopped": True}) + "\n").encode())
                conn.close()
                raise
            except Exception as e:  # noqa: BLE001
                resp = {"error": repr(e)}
            conn.sendall((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
            conn.close()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(10)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        log("QEMU reaped:", vm.pid, "exit", vm.returncode, "elapsed", round(time.time() - t0, 1))
        for p in (ctl_path, sock_path):
            try:
                os.unlink(p)
            except OSError:
                pass
        time.sleep(0.5)
    return 0


if __name__ == "__main__":
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda s, f: sys.exit(3))
    sys.exit(main())
