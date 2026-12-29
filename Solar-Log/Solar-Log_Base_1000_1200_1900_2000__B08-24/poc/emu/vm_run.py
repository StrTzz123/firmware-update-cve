#!/usr/bin/env python3
"""B08-24 full-system emulation driver (one VM at a time).

Boots the vendor kernel + vendor DTB of the Solar-Log Base image with a lab initramfs
(build_initramfs.py) on qemu-system-arm -M mcimx6ul-evk, logs the serial console, and when the
vendor boot has reached runlevel 5 tries an SSH password login as root through a slirp hostfwd.
The vendor /sbin/init, rc scripts, checkrootlogin.sh, chpasswd and sshd all run unmodified.

Usage:
  python3 -I vm_run.py --kernel boot/zImage --dtb boot/imx6ul-sds-sl60.dtb --initrd boot.cpio \
      --out <run dir> --password '<default password>' [--command 'id; ...'] [--timeout 400]
Writes into <run dir>: console.log (CR stripped), console.raw, tty3.log, qemu.log, qemu.cmd,
ssh_default_pw.txt, ssh_wrong_pw.txt, run.json. The VM is always terminated (SIGTERM, then SIGKILL).
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

SSH_OPTS = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "PubkeyAuthentication=no", "-o", "PreferredAuthentications=password",
            "-o", "NumberOfPasswordPrompts=1", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=5"]

SNAP_READY = "=== B08-24 snapshot 25 done ==="      # printed by /lab/watch ~45 s after init starts
SNAP_LATE = "=== B08-24 snapshot 45 done ==="       # ~90 s after init starts
SNAP_DONE = "=== B08-24 observe done ==="           # ~150 s after init starts


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Console:
    """Tail of the serial console file written by QEMU (-serial file:...)."""

    def __init__(self, raw_path):
        self.path = Path(raw_path)
        self.buf = bytearray()
        self.off = 0

    def text(self):
        with open(self.path, "rb") as f:
            f.seek(self.off)
            data = f.read()
        self.buf += data
        self.off += len(data)
        return bytes(self.buf).decode("latin1")


def ssh_login(port, password, command, log):
    """One non-interactive password login attempt. Returns the ssh exit code."""
    askpass = log.parent / "askpass.sh"
    askpass.write_text("#!/bin/sh\necho '%s'\n" % password.replace("'", "'\\''"))
    askpass.chmod(0o700)
    cmd = ["setsid", "-w", "ssh", "-p", str(port)] + SSH_OPTS + ["root@127.0.0.1", command]
    env = dict(os.environ, SSH_ASKPASS=str(askpass), SSH_ASKPASS_REQUIRE="force", DISPLAY=":0")
    t0 = time.time()
    try:
        p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=90)
        code, out = p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        code, out = -999, "ssh timed out after 90 s"
    text = ["$ ssh -p %d [client options] root@127.0.0.1 %r" % (port, command),
            "# password supplied through SSH_ASKPASS: %r" % password, out.rstrip("\n"),
            "ssh exit code: %d  (%.1f s)" % (code, time.time() - t0)]
    log.write_text("\n".join(text) + "\n")
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--dtb", required=True)
    ap.add_argument("--initrd", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--password", required=True, help="password under test (the vendor default)")
    ap.add_argument("--wrong-password", default="not-the-default-password")
    ap.add_argument("--command", default="id; echo ---; grep '^root:' /etc/shadow; uname -r")
    ap.add_argument("--timeout", type=int, default=400, help="hard limit for the whole run (s)")
    a = ap.parse_args()

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "qemu.pid").unlink(missing_ok=True)
    port = free_port()
    label = "B08-24-%d" % port
    cmd = ["qemu-system-arm", "-name", label, "-machine", "mcimx6ul-evk", "-m", "512M", "-accel", "tcg",
           "-nodefaults", "-no-reboot", "-display", "none", "-monitor", "none",
           "-kernel", os.path.abspath(a.kernel), "-dtb", os.path.abspath(a.dtb),
           "-initrd", os.path.abspath(a.initrd),
           "-append", "console=ttymxc0,115200 rdinit=/lab/start loglevel=4 panic=1",
           "-serial", "file:%s" % (out / "console.raw"),
           "-serial", "null", "-serial", "null", "-serial", "file:%s" % (out / "tty3.log"),
           "-nic", "user,restrict=on,ipv6=off,net=192.168.76.0/24,dhcpstart=192.168.76.10,"
                   "mac=52:54:00:08:24:01,hostfwd=tcp:127.0.0.1:%d-:22" % port,
           "-pidfile", str(out / "qemu.pid")]
    (out / "tty3.log").write_bytes(b"")
    (out / "console.raw").write_bytes(b"")
    (out / "qemu.cmd").write_text(" \\\n  ".join(cmd) + "\n")
    qemu_log = open(out / "qemu.log", "wb")
    t0 = time.time()
    vm = subprocess.Popen(cmd, stdout=qemu_log, stderr=subprocess.STDOUT)
    vm_pid = vm.pid

    def on_term(signum, frame):
        # SIGTERM to this driver (e.g. timeout(1)): raise so that the finally block stops the VM
        raise KeyboardInterrupt("driver got signal %d" % signum)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, on_term)
    result = {"label": label, "hostfwd_port": port, "ssh_default_pw_exit": None, "ssh_wrong_pw_exit": None,
              "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    con = Console(out / "console.raw")

    def elapsed():
        return time.time() - t0

    def wait_for(marker, limit):
        while elapsed() < min(limit, a.timeout):
            if marker in con.text():
                return True
            if vm.poll() is not None:
                return False
            time.sleep(1)
        return False

    def wait_ssh_banner(limit):
        """Wait until the guest sshd answers on the forwarded port (first time the vendor daemon is up)."""
        last = ""
        while elapsed() < min(limit, a.timeout):
            if vm.poll() is not None:
                break
            try:
                c = socket.create_connection(("127.0.0.1", port), timeout=5)
                c.settimeout(5)
                banner = c.recv(64)
                c.close()
                if banner.startswith(b"SSH-"):
                    result["sshd_banner_at_s"] = round(elapsed(), 1)
                    result["sshd_banner"] = banner.decode("latin1").strip()
                    return True
                last = repr(banner)
            except OSError as e:
                last = repr(e)
            time.sleep(5)
        result["sshd_banner_error"] = last
        return False

    try:
        result["reached_snapshot_25"] = wait_for(SNAP_READY, 200)
        result["sshd_up"] = wait_ssh_banner(300)
        # default password: retry only on transport errors, "Permission denied" is a final vendor answer
        for attempt in range(1, 5):
            code = ssh_login(port, a.password, a.command, out / "ssh_default_pw.txt")
            result["ssh_default_pw_exit"] = code
            result["ssh_default_pw_attempt"] = attempt
            if code == 0 or "Permission denied" in (out / "ssh_default_pw.txt").read_text():
                break
            if vm.poll() is not None or elapsed() > a.timeout - 60:
                break
            time.sleep(10)
        if result["ssh_default_pw_exit"] == 0:
            # the same daemon must reject another password: the specific hard-coded value is what works
            time.sleep(2)
            result["ssh_wrong_pw_exit"] = ssh_login(port, a.wrong_password, "id", out / "ssh_wrong_pw.txt")
        result["reached_observe_done"] = wait_for(SNAP_DONE, 340)
    finally:
        result["console_bytes"] = os.path.getsize(out / "console.raw")
        if vm.poll() is None:
            vm.send_signal(signal.SIGTERM)
            try:
                vm.wait(15)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        qemu_log.close()
        raw = (out / "console.raw").read_bytes()
        (out / "console.log").write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\r", b""))
        result["seconds"] = round(elapsed(), 1)
        result["qemu_exit"] = vm.returncode
        result["qemu_running_after"] = vm.poll() is None
        assert vm.poll() is not None, "qemu pid %d still running" % vm_pid
        (out / "run.json").write_text(json.dumps(result, indent=1) + "\n")
        print(json.dumps(result, indent=1))


if __name__ == "__main__":
    sys.exit(main())
