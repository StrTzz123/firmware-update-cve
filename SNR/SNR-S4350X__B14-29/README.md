# SNR SNR-S4350X — Unauthenticated root shell on the console port (systemd auto-login as root, hidden `Ctrl-^ ma` shell in /nos_console)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); also CWE-258 (Empty Password), CWE-912 (Hidden Functionality) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `SNR-S4350X-24(48)FC_V707R401C008.zip` → `SNR-S4350X-24(48)FC_V707R401C008.img` (V707R401C008; Linux 5.4.210 ARM64, Buildroot 2021.02.1, systemd 247) |
| SHA-256 | `e32eb42fd5afe918e08ad1aea90af4a413b4c4c850223a1312ea8872ed29a209` (ZIP) |
| Vendor | SNR |
| Firmware ID | B14-29 |
| Report date | 2026-12-29 |

## CVE Submission Summary
The SNR-S4350X firmware V707R401C008 grants an unauthenticated root shell on its management console UART. Systemd auto-logs in `root` with an empty password, and the foreground NOS console client `/nos_console` also spawns `/bin/sh` when it receives the hidden sequence `Ctrl-^ ma`. Dynamic verification under QEMU confirmed both passwordless console root access and the hidden `/nos_console` shell trigger.

- **Affected Product & Firmware**: SNR SNR-S4350X, firmware `V707R401C008` (`SNR-S4350X-24(48)FC_V707R401C008.zip`)
- **Vulnerability Type & CWE**: Missing authentication / empty password / hidden functionality (CWE-306, CWE-258, CWE-912)
- **Vulnerable Component / Function**: `serial-getty@.service` (`agetty -n -a root`), `etc/shadow`, and `/nos_console` (`system("/bin/sh")` at `0x4022c4`)
- **Attack Vector & Preconditions**: Physical (`AV:P`) access to the console UART (RJ-45, 115200 8N1), directly or via a console server / out-of-band terminal server; no credentials required
- **Confirmed Impact**: Unauthenticated `uid=0(root)` shell, full switch configuration and credential compromise, and persistent firmware replacement; CVSS 3.1: 6.8 (`CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`)

## Summary
The management console UART of the SNR-S4350X (V707R401C008) hands out a root shell to anyone who
can type on it: no login name and no password are ever requested. The vendor changed the systemd
unit `serial-getty@.service` to run `agetty -n -a root` (auto-login as root), the `root` account has
an empty password, and the NOS console client `/nos_console` that then owns the port executes
`system("/bin/sh")` when it receives the undocumented 3-byte sequence `Ctrl-^` `m` `a`. The attacker model is
access to the console port (physical access, or a console server / out-of-band management path);
the result is full control of the switch and persistent code execution through firmware replacement.
Emulation confirmed passwordless root login on `/dev/ttyAMA0` and the `Ctrl-^ ma` shell escape in `/nos_console`.
The shipped systemd boot path does not start the busybox `telnetd` entries present in `etc/inittab`
and `etc/init.d/S50telnet`.

## Vulnerability Details

### 1. PID 1 is systemd and the console getty logs in `root` automatically
- `/init:15` runs `exec /sbin/init "$@"`; `usr/sbin/init -> ../lib/systemd/systemd` (systemd 247).
- `usr/lib/systemd/system/serial-getty@.service:34`:
  `ExecStart=-/sbin/agetty -o '-p -f root' -n -a root --keep-baud "9600",115200,57600,38400,9600 %I $TERM`.
  The stock line 33 is commented out; `-a root` / `-f root` / `-n` log in `root` without asking for
  a user name or a password, and `Restart=always` (line 36) re-opens the session when it ends.
- `usr/lib/systemd/system/serial-getty@.service.d/buildroot-console.conf:2`: `DefaultInstance=ttyAMA0`,
  so the unit is instantiated on the console UART (the drop-in for `getty@.service` sets an empty
  `DefaultInstance=`, i.e. no virtual-console getty).
- `usr/bin/login -> busybox` (called as `login -f root`, i.e. pre-authenticated), `usr/bin/sh -> busybox`.

![image](image/1.png)

### 2. `root` has an empty password
`etc/shadow:1` is `root::10933:0:99999:7:::` (empty password field) and `etc/passwd:1` gives `root`
the shell `/bin/sh`.

![image](image/2.png)

### 3. What the auto-login shell runs: the NOS CLI client with a hidden shell
- `etc/profile:17-21` sources `/etc/profile.d/*.sh`; `etc/profile.d/dcn.sh:32` starts `/nos &` and
  `etc/profile.d/dcn.sh:47` runs `/nos_console` in the foreground of the console. `/nos_console`
  relays the console to the NOS CLI server (`/nos`, TCP 127.0.0.1:8686), so on real hardware the port
  shows the NOS CLI - running as a child of an unauthenticated root shell.
- `/nos_console` (21,360 B, AArch64) installs one handler for SIGINT, SIGTSTP and SIGQUIT
  (`bl signal@plt` at `0x402024`, `0x402030`, `0x40203c` → handler `sig_ctrl 0x401700`), so Ctrl-C / Ctrl-Z / Ctrl-\ do not
  interrupt it. Its stdin loop `read(0, &c, 1)` (`0x402214`) compares every console byte with a hidden
  key that `main` copies from `.rodata` into a stack buffer (`0x401f4c`-`0x401f50`; key at `0x402828` =
  `1e 6d 61 00`). After the three bytes `0x1e` (Ctrl-^), `m`, `a` in a row (`0x402248`-`0x4022a4`) it
  restores the terminal and calls `system("/bin/sh")` (`0x4022c4`; string `/bin/sh` at `0x402928`).
  A partial match is forwarded to the NOS unchanged, so nothing shows in the CLI.
- The same loop handles further hidden sequences: `0x1e`+`bcm` → `dcn_bcm_shell()` (`0x402340`),
  `0x1e`+`ctc` → `dcn_ctc_shell()` (`0x4023b4`), `0x1e`+`con` (5-byte compare) → a 658-byte
  "welcome to console select" menu and `dcn_console_slot_shell()` (`0x402478`). Further strings:
  `0x1e exit`, `0x1e xcon`, `bye`, `conout`, `reset`, `reboot`, and a `.data` object `backdoor_key`
  ({3, 29, 29, 32, 35, 61} as int32). They were not analysed further and are not needed here.

![image](image/3.png)

### 4. Busybox `telnetd -l /bin/ash` is not started by the shipped boot path
`etc/inittab:22` (`::sysinit:/usr/sbin/telnetd &`), `etc/inittab:41` (`ttyAMA0::respawn:-/bin/sh`)
and `etc/init.d/S50telnet:11` (`/usr/sbin/telnetd -l /bin/ash`) do exist, but they are
Buildroot's busybox-init / SysV skeleton. PID 1 is systemd, `etc/inittab` is never read, and no
unit or boot script runs `rcS` or `S50telnet` (screenshot 2: the only references to `telnetd`
outside those two files are none). The emulation below shows no listener on tcp/23 after boot.
Starting the script by hand still yields a root shell on tcp/23 without a login ("latent" telnet
path, shown for completeness only; it is not reachable without root in the shipped configuration).

## Proof of Concept
Precondition: access to the console port (RJ-45, 115200 8N1), e.g. a USB-UART cable or the console
server of the rack. No credentials are needed.

1. Power the switch on (or press Enter). No `login:` prompt appears; the console is auto-logged in
   as `root`, and the NOS CLI takes over the port through `/nos_console`.
2. Send the three bytes `1e 6d 61` - `Ctrl-^` (0x1e) followed by `m` and `a`; e.g. with a serial tool that
   can send raw bytes: `printf '\036ma' > /dev/ttyUSB0` (in `picocom` `Ctrl-^` is the program's own escape
   key, so start it with another `--escape` character). A `/bin/sh` prompt (`#`) replaces the CLI.
   Alternatively, whenever `/nos_console` terminates, the console is the auto-login root shell itself.
3. `id` prints `uid=0(root) gid=0(root) groups=0(root),10(wheel)`.
4. With root, persistence can be achieved by firmware replacement: the vendor `README_first.txt` documents
   `copy tftp://X.X.X.X/test.img mmc:nos.img` for writing a firmware image to the boot medium.

Reproduction in QEMU (what was really run): `poc/emu/README.md`; unpacker `poc/unpack_fw.py`;
console driver `poc/emu/console_session.py`; logs in `poc/emu/evidence*/`.

## Impact
Anyone with access to the console port - directly, or remotely through whatever terminal server
exposes it - obtains a root shell without any credential: full confidentiality (startup and running
configuration including SNMP/community, RADIUS and other keys stored on the device), full integrity
(configuration and persistent code through firmware replacement), and full availability of
the switch. Because the NOS CLI itself is only a child of this shell, the CLI's own authentication
does not help. The empty `root` password additionally affects every service that would consult
`/etc/shadow` if it were enabled.

## Suggested Remediation
1. Restore the stock getty behaviour: remove `-a root -n` (and `-f root`) from
   `serial-getty@.service`, so the console presents `login:` and requires a password; disable the
   getty entirely where a CLI-only console is wanted, and let `/nos_console` run from a systemd unit
   instead of a root login shell's profile.
2. Remove the `system("/bin/sh")` path (and the `backdoor_key` handlers) from `/nos_console`, or
   protect them with the NOS `enable` password.
3. Set a non-empty `root` password (or lock the account) and delete the unused busybox-init files
   `etc/inittab` and `etc/init.d/S50telnet` so that `telnetd -l /bin/ash` cannot be enabled by accident.

## Emulation Verification
The vendor ARM64 kernel `Image` (Linux 5.4.210) with its built-in initramfs was booted under QEMU 10.2.1
using `qemu-system-aarch64 -M virt,gic-version=3 -cpu cortex-a53 -accel tcg -smp 4 -m 2048 -nodefaults
-nic none -no-reboot -kernel _work/Image -append "console=ttyAMA0,115200 …" -initrd overlay.cpio`
(level: `full_system`). PID 1 is the vendor systemd 247; `serial-getty@ttyAMA0`, `/etc/profile`,
`etc/profile.d/dcn.sh`, and `/nos_console` are the unmodified vendor files.

To run the vendor userland through its console stdin loop, the `-initrd` overlay replaced the two
board storage mounts in `/etc/init.sh` with tmpfs mounts, added a root control shell on a second
serial port (`ttyAMA1`) for process inspection, and provided a local TCP listener on `127.0.0.1:8686`
plus `/tmp/nos_pid` for `/nos_console` to connect to.

- **Command**: `python3 -I poc/emu/console_session.py run _work _work/emu <sha256>` (driver, overlay
  builder, and logs in `poc/emu/`; transcript and raw console captures in `poc/emu/evidence/transcript.txt`,
  `console_raw.log`, and `ctl_raw.log`, with SHA-256 hashes in `poc/emu/evidence/SHA256SUMS`).

**Observed (transcript, T+0 … T+124 s):**

| Step | Observed guest output |
|---|---|
| boot | `[ OK ] Started Serial Getty on ttyAMA0.` / `Reached target Login Prompts.` - no `login:` or `Password:` is ever printed |
| processes (control port) | `pid=183 ppid=1 uid=0 stdin=/dev/ttyAMA0 cmd=-sh`, `pid=546 ppid=183 uid=0 stdin=/dev/ttyAMA0 cmd=/nos_console` |
| console, after `/nos_console` is stopped | `# id` → `uid=0(root) gid=0(root) groups=0(root),10(wheel)`; `this shell: pid=183 parent_pid=1 parent=systemd`; `tty` → `/dev/ttyAMA0`; `head -n1 /etc/shadow` → `root::10933:0:99999:7:::` |
| console, `/nos_console` in the foreground, bytes `1e 6d 61` | a root shell answers: `id` → `uid=0(root) …`; `this shell: pid=566 parent_pid=565 parent=nos_console` |
| network | `netstat -lntup`: only systemd-resolved (53/5355) - `listeners on tcp/23: 0` |
| latent path | `/etc/init.d/S50telnet start` → `Starting telnetd: OK`, `:::23 LISTEN 580/telnetd`; a client that sends no login/password gets `#` and `id` → `uid=0(root)` (`ps`: `/usr/sbin/telnetd -l /bin/ash`) |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

**Static claim vs. emulation**

| Claim | Result |
|---|---|
| console UART gives a root shell with no credential (systemd `agetty -n -a root`) | confirmed (`-sh`, uid 0, `/dev/ttyAMA0`; `id` = root) |
| `/nos_console` runs `system("/bin/sh")` on the hidden `Ctrl-^ ma` sequence | confirmed (parent of the new shell is `nos_console`) |
| `root` has an empty password (`etc/shadow`) | confirmed in the running guest (file content); `login` itself is never reached because of `-a root` |
| busybox `telnetd -l /bin/ash` is started at boot | not started at boot: no tcp/23 listener after boot; listener appears only after manually running `S50telnet` |

## References
- Firmware URL: https://data.nag.wiki/SNR%20Switches/Firmware/SNR-S4350X/recommended/SNR-S4350X-24(48)FC_V707R401C008.zip
- Firmware ID: B14-29
- Files: `usr/lib/systemd/system/serial-getty@.service`, `etc/shadow`, `etc/profile.d/dcn.sh`, `/nos_console`, `etc/inittab`, `etc/init.d/S50telnet`
