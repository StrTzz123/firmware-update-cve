# Siklu EtherHaul 1200/1200L/1200TL — Hard-coded debug password in the setuid-root CLI (`debug login`) grants a root shell

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials); also CWE-912 (Hidden Functionality), CWE-250 (Execution with Unnecessary Privileges) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `EH-1200_1200L_1200TL.ZIP` → `siklu-uimage-3.7.1-17201` (3.7.1.17201, built 2016-06-05) |
| SHA-256 | `90ef1e7b4dda166cc78da79de9e8afb137ea1b54f26eb7d359ab2620289d5f25` |
| Vendor | Siklu |
| Firmware ID | B11-12 |
| Report date | 2026-12-28 |

## Summary
The management CLI of the Siklu EtherHaul 1200 family, `/home/sw/bin/cli.bin`, is installed **setuid-root** and
contains an undocumented command, `debug login`. After asking for a user name (`root`) and a password, the CLI
compares `MD5(password)` with a digest that is **hard-coded in the binary** (`d75289f6bd0c25ed270541d5657486fd`,
shared by every device running this firmware). If they match it calls `setuid(0)`, `setgid(0)` and
`execle("/bin/sh", ...)`, i.e. it hands out an unrestricted root shell. Anybody who can log into the CLI as the
management account `admin` (SSH or console — a restricted CLI user, uid 501) and knows the debug password therefore
obtains full control of the unit, including the ability to flash arbitrary (unsigned) firmware.

## Vulnerability Details
**Component.** `home/sw/bin/cli.bin` (squashfs at image offset 0x20000; 36,912 bytes, SHA-256
`f989de950069acb730a600e2b827252700a6e9b87af309ba208c6e08e67ac10f`), ELF64 big-endian MIPS64 n64 (Cavium Octeon).
The mode stored in the image is `-rwsr-xr-x root:root` — it is the **only setuid-root file in the firmware**.
`cli.bin` is the login shell of the management account (`admin:x:501:1100:...:/usr/bin/cli.sh`, and `cli.sh` ends with
`../bin/cli.bin`), so it runs with euid 0 on behalf of a restricted CLI user. It imports only `setuid`/`setgid`
(no `getuid`/`seteuid`/...) and the only call sites are inside the function below, i.e. it never drops that privilege.

**Hidden command.** `CliLine::PerformEnter(char *line)` (`0x120003548`) is the CLI command dispatcher; its very first
statement is `strcmp(line, "debug login")` (`0x120003570`/`0x120003598`). A match jumps to `0x1200039ac`, which calls
`CliLine::ProcessDualStageAuthentAndExecShell()` (`0x120003260`).

![image](image/2.png)

**Authentication = one hard-coded string compare.** `RootShellAccess::AthenticateRootUser()` (`0x120003040`, the
misspelling is the vendor's symbol name):

1. `getenv("LOGNAME")` must be `admin`, otherwise it returns -1 (`0x120003074`-`0x1200030bc`).
2. prints `"\n Debug login: "`, reads a line with `fgets` and requires it to be `root` (`0x1200030f0`-`0x120003164`).
3. prints `"\n Password: "` and reads the password with echo switched off (`GetPasswd`, `0x12000318c`).
4. `RootShellAccess::str2md5()` (`0x120002f38`, libcrypto `MD5_Init/Update/Final` + `snprintf("%02x")`) digests the input and
   `strcmp()` compares the result with the constant at `.rodata` address `0x120006f58` (file offset `0x6f58`):
   `d75289f6bd0c25ed270541d5657486fd`. Zero means "authenticated" (`beqz $v0, 0x1200031f4` at `0x1200031d4`).

![image](image/1.png)

**What is spawned.** On success the caller runs `ControlRootShellAccess(true)` (re-creates the lock file
`/tmp/.rastamp`) and `RootShellAccess::ExecuteRootShell(true)` (`0x120002af8`): `fork()`, and in the child
`setuid(0)`, `setgid(0)` and `execle("/bin/sh", "sh", NULL, env)` with the 12-entry environment at `.data 0x1201075c0`
(`USER=root`, `LOGNAME=root`, `HOME=/home/sw`, `PWD=/root`, `SHELL=/bin/sh`, `GENERATED_PROFILE=/tmp/.profile`, ...).

**Attacker model / preconditions.** Network-adjacent or local access to the CLI (SSH via dropbear/PAM or the console
port) with the credentials of `admin`, plus knowledge of the debug password. There is no per-device secret: the digest
is compiled into the firmware, so one leaked password works on every unit of this (and presumably other) releases.
The `LOGNAME` check is only an environment variable, so it is not a real barrier for a local user either.

## Proof of Concept
Steps on a device (derived from the code; **not executed against real hardware**, see the note below):

```text
login: admin
Password: <admin password>
<cli> debug login

 Debug login: root

 Password: <debug password>      # MD5(password) must be d75289f6bd0c25ed270541d5657486fd
# id
uid=0(root) gid=0(root) ...
```

Note: the plaintext of the debug password was **not recovered** in this audit. A bounded, targeted dictionary check
(`poc/md5_dict_check.py`: 95,172 vendor/product-related candidates) found no match; no brute-force attack was run.
`poc/emu/evidence/md5_dict_check.txt` holds the result. Consequently the dynamic verification below had to force the
final branch; everything before and after it is executed from the unmodified vendor code.

## Emulation Verification
- **Level:** `user_mode` — `qemu-mips64` 10.2.1, `-cpu Octeon68XX`, on the unpacked vendor rootfs. Full-system emulation
  (Level 1) was not feasible: the firmware is a 64-bit big-endian Cavium Octeon Linux image and the harness only provides
  32-bit MIPS/ARM kernels; no BE MIPS64 kernel was available.
- **Preparations (scratch copies only, see `poc/emu/`):** (1) `poc/emu/tp_shim.py` patches a scratch copy of
  `lib64/ld-2.4.so`: this glibc keeps the TLS thread pointer in register `$26` and relies on the vendor kernel to load it
  after `set_thread_area`; qemu-user only implements the CP0 UserLocal register, so every dynamically linked binary of this
  image otherwise dies during TLS initialisation. The shim adds one `rdhwr $26,$29` after the `set_thread_area` call.
  (2) The interactive CLI needs the `cad` daemon's POSIX shared memory (unmodified `cli.bin` stops with
  `Shared memory attach ERROR` under qemu), so `poc/emu/debug_login_emu.py` runs a scratch copy of `cli.bin` whose `main()`
  is replaced by a 9-instruction trampoline that calls `ProcessDualStageAuthentAndExecShell()`. The functions analysed
  above are untouched. The guest is driven through a pty; qemu is wrapped in bwrap so that `/tmp/.rastamp` stays inside the
  scratch tree.
- **Command:**
  `python3 poc/emu/debug_login_emu.py <scratch_rootfs> reject|force <out_dir>` →
  `qemu-mips64 -cpu Octeon68XX -L <rootfs> -strace -E LOGNAME=admin -E HOME=/home/sw -E LD_LIBRARY_PATH=/home/sw/lib64 ... <rootfs>/home/sw/bin/cli.bin.emu`
- **Observed (variant `reject`, vendor logic untouched):** the vendor code prints ` Debug login: ` and ` Password: `,
  switches echo off (`ioctl TCSETS`), and for the wrong password returns without any `fork`/`execve`; the process ends with
  `exit_group` (image 4, part A).
- **Observed (variant `force`, the single `beqz` after the `strcmp` turned into an unconditional branch):**
  the post-authentication path runs `open("/tmp/.rastamp",O_WRONLY|O_CREAT|O_TRUNC,0666)`, `clone(...)`, `setuid(0)`,
  `setgid(0)`, `execve("/bin/sh",{"sh",NULL})`; the shell executes the typed command and exits with `exit_group(0)`.

![image](image/3_emulation.png)

![image](image/4_emulation.png)

| Static claim | Dynamic result |
|---|---|
| hidden command `debug login` → `ProcessDualStageAuthentAndExecShell` | entered via trampoline (dispatcher not run); prompts and checks executed as shipped |
| wrong password → no shell | confirmed (`reject`: no fork/exec) |
| matching password → `setuid(0)`, `setgid(0)`, `execle("/bin/sh")` | branch forced (plaintext unknown); syscalls observed in that order |
| root on the device | **not verified in emulation**: qemu-user runs the guest as the unprivileged host user, so `setuid(0)`/`setgid(0)` return -1 and `id -u` prints 1000; on the device `cli.bin` is setuid-root |
| update gate is CRC32 only (`usr/bin/mkimage -l`, run by `swupgrd`) | image 4, part B: vendor `mkimage -l` rejects a modified image (`has corrupted data!`) but accepts it (rc=0, `Image Name: 3.7.1.17201`) once the plain CRC32s are recomputed — no key |

## Impact
An authenticated CLI user (`admin`) escalates to root: read/modify configuration, keys and `/etc/shadow` (which also
ships static `root`/`admin` hashes), disable logging, and persist. Because the update chain performs no signature
verification (CRC32 only), a root shell is enough to install permanent malicious firmware (bootloader, kernel, rootfs)
on the radio unit and to pivot into the management network.

## Suggested Remediation
1. Remove the `debug login` / `RootShellAccess` code and the hard-coded digest from production `cli.bin`; if an
   engineering mode is really required, authenticate it with a per-device secret stored outside the image and audit its use.
2. Take the setuid-root bit off `cli.bin`: run the CLI unprivileged and perform privileged actions through an audited
   daemon with per-command authorisation.
3. Verify firmware signatures (e.g. U-Boot verified boot plus a signature check in `swupgrd`) and remove the static
   default credentials, so that a single compromised CLI account cannot become a persistent root-level compromise.

## Verification notes
- Re-verified against the firmware file (read-only, unpacked with Python `zipfile` + `unsquashfs`): symbol addresses
  (`str2md5` 0x120002f38, `GetPasswd` 0x120002cb0, `AthenticateRootUser` 0x120003040, `ControlRootShellAccess` 0x120002a50,
  `ExecuteRootShell` 0x120002af8, `ProcessDualStageAuthentAndExecShell` 0x120003260), the strings and the setuid mode.
- Corrections / additions to the original analysis (`analysis_batch_11/runs/B11-12/report.md`, issue #2):
  the trigger is the CLI line `debug login` (not stated before); the preconditions `LOGNAME=admin` and login name `root`
  were added; `cli.bin` is setuid-root in the image (not mentioned before — the setuid bit is lost when extracting as a
  non-root user, it is only visible with `unsquashfs -ll`); `GetPasswd` is called at `0x12000318c` (not `0x120003174`,
  which loads the ` Password: ` string); the `strcmp` against the constant is `jalr` at `0x1200031cc` whose delay slot
  `0x1200031d0` loads the digest pointer, followed by `beqz $v0` at `0x1200031d4`.
- The other issues of the original report (encrypted-script mechanism, MD5-only u-boot upgrade, DIP write protection,
  static `root`/`admin` hashes) were not re-verified here, except the `/etc/shadow` and `/etc/passwd` entries and the
  `mkimage` CRC-only behaviour. The uImage header/data CRC32 values (`b8503af8` / `6f38bf66`) were recomputed and match.

## References
- Firmware URL: https://download.discomp.cz/Siklu/fw/EH-1200_1200L_1200TL.ZIP
- Firmware ID: B11-12
- https://cwe.mitre.org/data/definitions/798.html, https://cwe.mitre.org/data/definitions/912.html
