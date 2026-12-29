#!/usr/bin/env python3
"""Function-level dynamic verification of the `debug login` backdoor of the vendor cli.bin
(Siklu EtherHaul 3.7.1.17201, MIPS64 n64 big-endian) under qemu-mips64 (user mode).

cli.bin's interactive main loop needs the `cad` daemon's POSIX shared memory, which cannot
come up in user-mode emulation (cli.bin stops with "Shared memory attach ERROR"), so the
vulnerable call chain is entered through a small entry trampoline written into a SCRATCH
COPY of cli.bin (cli.bin.emu, never the firmware image).  The first nine instructions of
main() are replaced by

    daddiu $a0, $sp, -0x800    ; $a0 = scratch buffer below the stack pointer (used as `this`)
    lui    $t9, 0x120          ; $t9 = 0x120003260  (MIPS PIC calling convention: callee
    dsll   $t9, $t9, 8         ;        derives its $gp from $t9)
    daddiu $t9, $t9, 0x3260
    lui    $ra, 0x120          ; return address = _exit@plt (0x120006ce0): main() was never
    dsll   $ra, $ra, 8         ;   entered, so the normal exit handlers must not run
    daddiu $ra, $ra, 0x6ce0
    jr     $t9                 ; CliLine::ProcessDualStageAuthentAndExecShell()
    nop

Everything from ProcessDualStageAuthentAndExecShell on is executed exactly as shipped:
  RootShellAccess::ControlRootShellAccess(true)      (re-creates /tmp/.rastamp)
  RootShellAccess::AthenticateRootUser()  getenv("LOGNAME")=="admin"; " Debug login: " must be
      "root"; " Password: " -> GetPasswd() -> str2md5() -> strcmp with the hardcoded MD5
  on success: RootShellAccess::ExecuteRootShell(true)  fork, setgid(0), setuid(0),
      execle("/bin/sh", "sh", NULL, {"USER=root", "LOGNAME=root", ...})

variants:
  reject : vendor logic untouched.  Password "wrong-password" is typed: md5(input) !=
           hardcoded hash -> the function returns and no shell is spawned.
  force  : the single branch `beqz $v0, 0x1200031f4` after the strcmp (0x1200031d4) is
           changed to an unconditional `b` so the post-authentication branch is taken.
           The plaintext of the hardcoded hash is not known, so this one branch has to be
           forced; it is the only additional change and is stated in the report.

qemu is run inside bwrap with <scratch_rootfs>/tmp bound over /tmp so that the guest's
/tmp/.rastamp stays inside the scratch tree, and with a pty as stdin/stdout (the vendor
code needs a terminal for tcgetattr/tcsetattr and for the spawned shell).

usage: debug_login_emu.py <scratch_rootfs> <reject|force> <out_dir>
The scratch rootfs must contain the ld.so thread-pointer shim (see tp_shim.py).
"""
import os
import pty
import select
import struct
import subprocess
import sys
import time

# words as emitted by clang -target mips64-linux-gnuabi64 -march=octeon for the snippet below
TRAMPOLINE = [0x67A4F800, 0x3C190120, 0x0019CA38, 0x67393260, 0x3C1F0120, 0x001FFA38, 0x67FF6CE0,
              0x03200008, 0x00000000]
MAIN_OFF = 0x64E8                  # file offset of main() (va 0x1200064e8)
CMP_OFF = 0x31D4                   # file offset of `beqz $v0, 0x1200031f4` (va 0x1200031d4)
BEQZ_V0_OK = 0x10400007            # original
B_OK = 0x10000007                  # forced: b 0x1200031f4


def build(src, dst, variant):
    d = bytearray(open(src, "rb").read())
    assert struct.unpack(">I", d[CMP_OFF:CMP_OFF + 4])[0] == BEQZ_V0_OK, "unexpected cli.bin"
    for k, w in enumerate(TRAMPOLINE):
        d[MAIN_OFF + 4 * k: MAIN_OFF + 4 * k + 4] = struct.pack(">I", w)
    if variant == "force":
        d[CMP_OFF:CMP_OFF + 4] = struct.pack(">I", B_OK)
    open(dst, "wb").write(d)
    os.chmod(dst, 0o755)
    out = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", "--start-address=0x1200064e8",
                          "--stop-address=0x12000650c", dst], capture_output=True, text=True).stdout
    return "\n".join(l.strip() for l in out.splitlines() if l.strip()[:4] == "1200" and ":" in l)


def main():
    rootfs, variant, out = sys.argv[1], sys.argv[2], sys.argv[3]
    assert variant in ("reject", "force")
    os.makedirs(out, exist_ok=True)
    src = os.path.join(rootfs, "home/sw/bin/cli.bin")
    emu = src + ".emu"
    tramp_dis = build(src, emu, variant)
    tag = "debug_login_%s" % variant
    argv = ["bwrap", "--bind", "/", "/", "--bind", os.path.join(rootfs, "tmp"), "/tmp", "--dev", "/dev",
            "--proc", "/proc", "--die-with-parent", "--", "qemu-mips64", "-cpu", "Octeon68XX", "-L", rootfs,
            "-strace",
            "-E", "LOGNAME=admin", "-E", "HOME=/home/sw", "-E", "PATH=/home/sw/bin:/usr/bin:/bin",
            "-E", "SHELL=/bin/sh", "-E", "TERM=vt102", "-E", "LD_LIBRARY_PATH=/home/sw/lib64", emu]
    mfd, sfd = pty.openpty()
    ferr = open(os.path.join(out, tag + ".strace.txt"), "wb")
    p = subprocess.Popen(argv, stdin=sfd, stdout=sfd, stderr=ferr, close_fds=True)
    os.close(sfd)
    steps = [("root\n", 1.5), ("wrong-password\n" if variant == "reject" else "anything\n", 1.5)]
    if variant == "force":
        steps.append(("id -u; echo SHELL_ALIVE UID=$UID LOGNAME=$LOGNAME; exit\n", 2.5))
    stdin_log, captured = [], bytearray()
    try:
        for data, delay in steps:
            end = time.time() + delay
            while time.time() < end:
                r, _, _ = select.select([mfd], [], [], 0.2)
                if r:
                    try:
                        captured += os.read(mfd, 65536)
                    except OSError:
                        break
            if p.poll() is not None:
                break
            os.write(mfd, data.encode())
            stdin_log.append(data)
        end = time.time() + 25
        while time.time() < end and p.poll() is None:
            r, _, _ = select.select([mfd], [], [], 0.5)
            if r:
                try:
                    captured += os.read(mfd, 65536)
                except OSError:
                    break
        if p.poll() is None:
            p.kill(); p.wait()
            stdin_log.append("<killed after 25 s>")
        p.wait()
    finally:
        ferr.close()
        os.close(mfd)
        if os.path.exists(emu):
            os.remove(emu)
    so = bytes(captured).decode("latin-1").replace("\r\n", "\n").replace("\r", "")
    st = open(os.path.join(out, tag + ".strace.txt"), "rb").read().decode("latin-1")
    keys = ("set_thread_area", "getenv", "/tmp/.rastamp", "fork", "clone", "setgid", "setuid", "execve", "wait4",
            "exit_group", "write(1", "write(2", "SIG", "ioctl(0")
    lines = ["# variant: %s" % variant,
             "$ %s  %s/home/sw/bin/cli.bin.emu" % (" ".join(argv[argv.index("qemu-mips64"):-1]), rootfs),
             "# (qemu wrapped in: %s)" % " ".join(argv[:argv.index("--")]),
             "# cli.bin.emu = scratch copy of cli.bin with the entry trampoline at main():",
             tramp_dis,
             "# (stdin, staged) " + " | ".join(repr(s) for s in stdin_log),
             "# qemu exit code: %s" % p.returncode, "",
             "# ---- pty (guest stdout + typed input) ----", so.rstrip("\n"), "",
             "# ---- guest syscalls (-strace, filtered) ----"]
    for line in st.splitlines():
        if any(k in line for k in keys):
            lines.append(line.split(" ", 1)[1][:170] if " " in line else line)
    text = "\n".join(lines) + "\n"
    open(os.path.join(out, tag + ".transcript.txt"), "w").write(text)
    print(text)


if __name__ == "__main__":
    main()
