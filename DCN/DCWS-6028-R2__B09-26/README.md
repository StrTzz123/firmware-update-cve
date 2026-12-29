# DCN DCWS-6028-R2 — Serial console is an unauthenticated root shell; `nos_console` hides key and signal sequences that run `system("/bin/sh")`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); secondary CWE-912 (Use of Hidden Functionality) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | DCWS-6028-R2_7.5.3.0(R0100.0053).zip (7.5.3.0 R0100.0053) |
| SHA-256 | ff550d802166bbaba599fdb63518754ee6886cb3195d83368df4554b0c38fe1a |
| Vendor | DCN (Digital China Networks) |
| Firmware ID | B09-26 |
| Report date | 2026-12-29 |

## Summary

The DCWS-6028-R2 boots from an initramfs whose `/etc/inittab` (line 2: `console::respawn:-/bin/sh`)
respawns `/bin/sh` directly on the serial console and whose `/etc/profile` starts the CLI front-end
`./nos_console` from that root shell. No getty, login or password is ever involved: the only thing
between the console port and root is `nos_console`, a 12 KB relay that forwards keystrokes to the CLI
server of `nos` at `127.0.0.1:8686`. That relay contains undocumented escapes which execute
`system("/bin/sh")` with the console's root privileges (or exit directly back to the inittab root
shell via `0x1e "lsh"`): a single Ctrl-C while it is still waiting for the CLI server, the byte
sequence `0x1e "ma"`, and the six-step signal sequence Ctrl-C, Ctrl-Z, 3 s idle, Ctrl-C, Ctrl-C,
Ctrl-Z (`backdoor_key[]`). A further sequence, `0x1e "bcm"`, attempts to relay the console to
`127.0.0.1:8989`, where `nos` implements a single-session Broadcom diagnostic shell (`dcn_linux_bcm_shell`,
opened only when triggered on `127.0.0.1:8686` by an undecoded 4-byte message). Anyone who can type
on the console port — no credentials, no tools beyond a terminal — obtains immediate root access.

## Vulnerability Details

**Firmware layout.** `nos.img` (23,001,193 bytes) = 0x100-byte header (magic `nos.img`, board magic
`ScFB@@oXY` at 0x60) + uImage (`Linux-3.6.5+`, ARM, load 0x81008000, data CRC OK) + gzip kernel
Image. The Image embeds a newc CPIO initramfs (gzip member at Image offset 0x4e6e98, 303 entries):
BusyBox v1.20.2, glibc 2.18, `nos.lzma` (the 67 MB dcnos ELF) and `nos_console`. Everything is
ARMv7 BE8 (big-endian data, little-endian instructions).

**1. The console is a root shell by design.** `/init -> bin/busybox` (init) reads `/etc/inittab`;
line 2 respawns `/bin/sh` on the console device with no login program. `/etc/profile` (run by that
shell) starts `./nos &` and then `./nos_console` in the foreground.

![image](image/1.png)

**2. `nos_console` is the only gate.** `main()` (0x8cd4) opens `/dev/reservedramdrv` (Broadcom
reserved-RAM driver; without it the program returns -1 immediately), installs `sig_ctrl` for
SIGINT, SIGTSTP and SIGQUIT, then loops on `connect(127.0.0.1:8686)` once per second until the CLI
server of `nos` answers. It then sets the attached flag `[0x11994] = 1`, puts the tty into no-echo
mode, arms a 3-second `alarm()` (SIGALRM and SIGPIPE also go to `sig_ctrl`) and relays every byte
from stdin to that socket. The CLI login of dcnos therefore happens *behind* `nos_console`.

**3. Hidden sequences in `main()`.** Three strings copied from `.rodata` are matched against the
keystream before it is forwarded (`poc/static/nos_console_main.dis.txt`):

| Console input while `nos_console` runs | Code | Effect |
|---|---|---|
| `0x1e` `m` `a` (Ctrl-^ m a) | 0x914c-0x9154 -> 0x91ac-0x91cc | restore cooked tty, `system("/bin/sh")` |
| `0x1e` `b` `c` `m` | 0x90f0-0x9114 -> `dcn_bcm_shell` 0x94f4 | relay the console to 127.0.0.1:8989 until `0x1e` `e` `x` `i` `t` |
| `0x1e` `l` `s` `h` | 0x9170-0x9178 -> 0x9184-0x91a0 | restore tty, close socket, return -1 -> back in the inittab root shell |

![image](image/2.png)

**4. The signal handler is a second backdoor.** `sig_ctrl()` (0x92e0) maps SIGINT to 3, SIGQUIT to
0x1c, SIGTSTP to 0x1a and SIGALRM (the 3-second idle tick) to 0, and adds that value to a running sum
`backdoor_sum` which it compares with `backdoor_key[backdoor_num]`. `backdoor_key[6]` at vaddr
0x11970 (file offset 0x1970) is `{3, 29, 29, 32, 35, 61}`; six consecutive matches run
`system("/bin/sh")` (0x94c4), i.e. Ctrl-C (+3), Ctrl-Z (+26), 3 s idle (+0), Ctrl-C, Ctrl-C, Ctrl-Z.
Any other key or a wrong sum resets the state. In addition, if the handler runs while the attached
flag is still 0 (`main` waiting for the CLI server), it runs `system("/bin/sh")` at once (0x946c).

![image](image/3.png)

**5. The far end of `0x1e "bcm"` (conditional on `8989` activation).** `nos` contains
`init_shell_msg_task` (`0x01565258`), which binds `127.0.0.1:0x21ee` (`8686`), and
`dcn_linux_bcm_shell` (`0x01565110`), which binds `127.0.0.1:0x231d` (`8989`), accepts one
connection, runs the Broadcom SDK shell processor `sh_process(-1, "BCM", 1)` without an
authentication prompt, closes its sockets, and returns (`poc/static/nos_dcn_linux_bcm_shell.dis.txt`).
However, `dcn_linux_bcm_shell` is not started at boot: `init_shell_msg_task` calls it from
`0x0156542c` only after receiving an undecoded 4-byte sequence on the `8686` CLI connection
(`poc/static/nos_init_shell_msg_task.dis.txt`), whereas `0x1e "bcm"` in `nos_console` calls
`dcn_bcm_shell()` (`0x94f4`) directly without sending any trigger to `8686` and exits after seven
1-second `connect(127.0.0.1:8989)` retries if port `8989` is not already open.

**Attacker model and preconditions.** Access to the device's console port (a serial terminal, a USB
console cable, or the console server the appliance is wired to) while the device is running or
booting. No account, no password, no network access, no tool other than a terminal emulator. The
Ctrl-C variant needs only that `nos` has not finished starting (or has died) — true during every
boot, since `nos` is a 67 MB program.

## Proof of Concept

On the console port of a running device (0x1e = Ctrl-^ on most terminal emulators, or send the raw byte):

1. **Ctrl-C** while `nos` is still initialising (the CLI login banner has not appeared yet): a `#`
   prompt appears immediately — a root shell whose parent is `nos_console`.
2. Once the CLI login prompt is shown, type **Ctrl-^ `m` `a`**: root shell. Type `exit` to return
   to the CLI relay.
3. Or type **Ctrl-C, Ctrl-Z, wait 3 seconds, Ctrl-C, Ctrl-C, Ctrl-Z**: root shell.
4. Type **Ctrl-^ `b` `c` `m`**: `nos_console` attempts to connect and relay the console to
   `127.0.0.1:8989` until Ctrl-^ `e` `x` `i` `t` (reaching `BCM>` on hardware requires `nos` to have
   already opened `8989` via its `8686` trigger; in emulation only the client-side relay against a
   stand-in listener was tested).
5. Type **Ctrl-^ `l` `s` `h`**: `nos_console` terminates and the inittab root shell takes over.
6. From any of the root shells (steps 1–3 or 5), `/mnt/nandflash/nos.img` (mounted by `/etc/init.sh`;
   `/etc/unmakepkg.sh` checks only header magic/board/CRC in user space) is directly writable as root
   (bootloader-level verification is outside this firmware package and was not audited here).

`poc/emu/vm_console_poc.py` performs steps 1-5 automatically against an emulated device
(`poc/README.md`).

## Emulation Verification

- **Level:** full-system QEMU (`qemu-system-arm` 10.2.1, TCG), one VM, no network device.
- **Guest:** the unmodified vendor initramfs (`root.cpio`, sha256 436ec456e2c97e75d9786f95c4be5ea0cd7d721b383948cf0c9e42627df467d8,
  re-extracted with `poc/unpack.py`, identical to the one in `emulation_evidence/`) on the
  lab-built ARMv7 BE8 Linux 6.6.90 kernel `emulation_evidence/virt-be8.uImage` (sha256 888d8906…).
  The vendor 3.6.5 Broadcom iProc kernel has no QEMU machine and stops in early boot
  (`emulation_evidence/README_run.md`); the Broadcom kernel modules are rejected by the lab kernel,
  so the vendor `./nos` dies with SIGSEGV and offers neither its CLI server nor the BCM shell.
- **Command:** `python3 -I poc/unpack.py "$FW" _work/fw && python3 -I poc/emu/vm_console_poc.py _work/run2 emulation_evidence/virt-be8.uImage _work/fw/root.cpio`, which runs
  `qemu-system-arm -name B09-26-poc -machine virt,highmem=off -cpu cortex-a15 -smp 1 -m 512M -nodefaults -display none -no-reboot -monitor none -chardev socket,id=ser0,path=serial.sock,server=on,wait=on -serial chardev:ser0 -kernel virt-be8.uImage -initrd root.cpio -append "console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=4 panic=-1 rootfstype=ramfs rdinit=/init"`
  and drives the serial console as an attacker would. Transcript: `poc/emu/run1/console.txt`
  (verbatim bytes in `console.raw.log`, per-step verdicts in `qemu.json`; all 11 steps pass, 66 s).
- **Lab stand-ins** (typed at the guest console, guest RAM only, no vendor file patched): a regular
  1 MiB file in place of the driver node `/dev/reservedramdrv`; a `root` line in `/etc/passwd`
  (this busybox `inetd` needs one); busybox `inetd` on tcp/8686 and tcp/8989 running
  `dd of=/tmp/*.log` in place of the two servers inside `nos`.

| Static claim | Observed in the emulated device |
|---|---|
| inittab:2 gives the console a shell without login | boot ends at `/ # ` with no login / password / "press Enter" text; `id` prints `uid=0 gid=0`; the shell (pid 74, tty 204,64) is a child of init (steps 1-2) |
| without the Broadcom driver `nos_console` returns -1 | `./nos_console` exits with status 255 (lab only: the driver cannot load in QEMU; on the device it exists) |
| Ctrl-C before the CLI server answers -> `system("/bin/sh")` | `^C` then a shell with `uid=0 gid=0`; ancestry `sh <- sh <- nos_console <- sh <- init` (step 5) |
| `0x1e "ma"` -> `system("/bin/sh")` | nested shell `uid=0(root)` under `nos_console`; the relay log holds `hello\n` and `0x1e "xyz"` but not `0x1e "ma"` (step 7) |
| signal sequence needs the 3-second tick | `^C ^Z ^C ^C ^Z` typed quickly: no shell, `id` is forwarded (step 8); `^C ^Z <3 s> ^C ^C ^Z`: root shell (step 9) |
| what reaches the CLI socket | `a 03 1a 03 03 1a 00 "id\n" a 03 1a 00 03 03 … 1e "bcm"`: the handler forwards one byte per matched signal, the sixth signal of the backdoor is not forwarded |
| `0x1e "bcm"` -> relay to 127.0.0.1:8989 | tcp/8989 log = `0a` + the line typed + `t` (last byte of `0x1e "exit"`) (steps 10-11) |
| `0x1e "lsh"` ends `nos_console` | `nos_console status=255`, back in the console root shell (step 11) |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Not verified in emulation: the vendor kernel, the dcnos CLI login on tcp/8686 and the BCM shell on
tcp/8989 (both replaced by loggers), the baud rate of the real port, and the flash image replacement.
Side observation from the lab: when the peer of the CLI socket disappears, `sig_ctrl` handles SIGPIPE
by calling `send()` again on the dead socket, which raises SIGPIPE again; at the SCHED_FIFO priority
that `nos_console` assigns itself this loop froze the emulated device (first lab run, discarded).

## Verification notes

Re-verified against the firmware file (sha256 above, read-only; every file re-extracted with
`poc/unpack.py` and hashed, listings in `poc/static/`): `/etc/inittab`, `/etc/profile`,
`/etc/init.sh`, the ELF headers, symbols and full disassembly of `nos_console` (capstone, BE8), the
`backdoor_key` bytes, and the two functions of `nos` that own tcp/8686 and tcp/8989. Differences from
the batch analysis report (`state/batch_09_reports/B09-26/report.md`, issue 2):

1. `backdoor_key` is not a six-key sequence `{0x03,0x1d,0x1d,0x20,0x23,0x3d}`: it is an array of six
   int32 running sums `{3,29,29,32,35,61}` (24 bytes at 0x11970) checked in `sig_ctrl`; the inputs are
   Ctrl-C, Ctrl-Z, a 3-second idle tick, Ctrl-C, Ctrl-C, Ctrl-Z. 0x1d is a sum, not a key.
2. `main` (0x8cd4) does not call `dcn_bcm_shell` "on a hit of the key": the call at 0x9114 follows
   the separate byte sequence `0x1e "bcm"`.
3. `dcn_bcm_shell` (0x94f4) does not fork/exec `/bin/sh`: it connects to 127.0.0.1:8989 and relays
   console bytes (exit string `0x1e "exit"`). `system("/bin/sh")` is called from `main` at 0x91cc
   (`0x1e "ma"`), and from `sig_ctrl` at 0x9474 (not attached) and 0x94c4 (backdoor sequence).
4. Two further behaviours are missing from the original report: Ctrl-C before the CLI server answers
   already gives a shell, and `0x1e "lsh"` terminates `nos_console` (return to the inittab shell).
5. Line 2 of initramfs `/etc/inittab` is confirmed verbatim as `console::respawn:-/bin/sh` (`console`
   is the BusyBox `inittab` tty id field; `2:` in `grep -n` output is the line number). The earlier
   Codex emulation (`emulation_evidence/`) only proved boot to this prompt; the `nos_console` escapes
   were first exercised dynamically by this report.

## Impact

Full confidentiality, integrity and availability loss on the wireless controller and its managed AP
network: unauthenticated root shell access on the serial console allows reading device configuration
(including CLI and SNMP credentials), tampering with or disabling the control plane, and modifying
files on `/mnt/nandflash` (including `/mnt/nandflash/nos.img`; user-space `/etc/unmakepkg.sh` performs
no signature verification, though out-of-package bootloader checks were not audited). When
`dcn_linux_bcm_shell` on `127.0.0.1:8989` has been activated via the CLI channel, the `0x1e "bcm"`
relay also bridges the console to the unauthenticated Broadcom SDK diagnostic shell.

## Suggested Remediation

1. Run a real login on the console: replace `console::respawn:-/bin/sh` in `/etc/inittab` with a `getty`/`login`
   (or make `nos_console` the only console process, started by init with `respawn`, with no shell
   behind it).
2. Remove the hidden paths from `nos_console`: the `system("/bin/sh")` calls in `main` and
   `sig_ctrl`, the `backdoor_key[]` sequence, the `0x1e` sequences and the tunnel to tcp/8989; close
   the unauthenticated BCM shell in `nos` or bind it only in an explicit, password-protected
   service mode.
3. Sign firmware images and verify the signature in the bootloader before executing
   `/mnt/nandflash/nos.img`, so that console or CLI access alone cannot make changes persistent.

## References

- Firmware URL: https://data.nag.wiki/DCN/AC/DCWS-6028-R2/fw/DCWS-6028-R2_7.5.3.0%28R0100.0053%29.zip
- Firmware ID: B09-26 (batch report `state/batch_09_reports/B09-26/`, verdict NO_VERIFY)
- Evidence in this directory: `poc/static/` (listings), `poc/emu/run1/` (emulation transcript),
  `emulation_evidence/` (earlier boot-only emulation and the lab kernel)
