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

## CVE Submission Summary
Siklu EtherHaul 1200/1200L/1200TL firmware ships a setuid-root management CLI (`cli.bin`) containing an undocumented `debug login` command that authenticates against a single hard-coded MD5 password digest and spawns a root shell. Any user who can log in as the restricted `admin` CLI account and knows the shared debug password gains full root control of the device. User-mode emulation of the vendor binary confirmed the password check behavior and execution of the post-authentication `setuid(0)`/`setgid(0)`/`/bin/sh` path.

- **Affected Product & Firmware:** Siklu EtherHaul 1200/1200L/1200TL, firmware `3.7.1.17201` (`EH-1200_1200L_1200TL.ZIP`, `siklu-uimage-3.7.1-17201`, built 2016-06-05).
- **Vulnerability Type & CWE:** CWE-798 (Use of Hard-coded Credentials, primary); also CWE-912 (Hidden Functionality) and CWE-250 (Execution with Unnecessary Privileges). CVSS 3.1: 8.8 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/home/sw/bin/cli.bin` (setuid-root, euid 0): `CliLine::PerformEnter` (`0x120003548`) → `RootShellAccess::AthenticateRootUser` (`0x120003040`) → `RootShellAccess::ExecuteRootShell` (`0x120002af8`).
- **Attack Vector & Preconditions:** Remote SSH (or local console) CLI access as `admin` (`LOGNAME=admin`), invoking `debug login` with login `root` and the shared debug password (`MD5` = `d75289f6bd0c25ed270541d5657486fd`).
- **Confirmed Impact:** Escalation from restricted CLI user (uid 501) to unrestricted root shell, enabling full configuration/credential compromise and persistent installation of unsigned firmware (CRC32-only update check).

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
Steps on an affected device (derived from static analysis of `cli.bin`):

```text
login: admin
Password: <admin password>
<cli> debug login

 Debug login: root

 Password: <debug password>      # MD5(password) must be d75289f6bd0c25ed270541d5657486fd
# id
uid=0(root) gid=0(root) ...
```

Note: the plaintext of the debug password was not recovered in this audit. A bounded, targeted dictionary check
(`poc/md5_dict_check.py`: 95,172 vendor/product-related candidates) found no match; results are recorded in
`poc/emu/evidence/md5_dict_check.txt`. Accordingly, dynamic verification forced only the final password-comparison
branch while executing everything before and after it from the vendor code.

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

## Emulation Verification
- **Environment:** user-mode emulation with `qemu-mips64` 10.2.1 (`-cpu Octeon68XX`) on the unpacked vendor rootfs.
- **Preparations (scratch copies only, see `poc/emu/`):**
  (1) `poc/emu/tp_shim.py` patches a scratch copy of `lib64/ld-2.4.so`: this glibc keeps the TLS thread pointer in
  register `$26` and relies on the vendor kernel to load it after `set_thread_area`, whereas qemu-user implements the
  CP0 UserLocal register; the shim adds one `rdhwr $26,$29` after `set_thread_area` so dynamically linked vendor
  binaries initialise TLS normally.
  (2) Because the interactive CLI attaches to POSIX shared memory of the `cad` daemon, `poc/emu/debug_login_emu.py`
  runs a scratch copy of `cli.bin` whose `main()` is replaced by a 9-instruction trampoline that calls
  `ProcessDualStageAuthentAndExecShell()` directly; all functions under test are untouched. The guest is driven
  through a pty, with qemu wrapped in bwrap so `/tmp/.rastamp` stays inside the scratch tree.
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
| hidden command `debug login` → `ProcessDualStageAuthentAndExecShell` | post-authentication routine entered via trampoline; password prompts and checks executed as shipped |
| wrong password → no shell | confirmed (`reject`: prompts and echo-off observed; no fork/exec, clean `exit_group`) |
| matching password → `setuid(0)`, `setgid(0)`, `execle("/bin/sh")` | post-authentication path executed (`force` variant, comparison branch forced); `setuid(0)`, `setgid(0)` and `execve("/bin/sh")` syscalls observed in that order |
| update gate is CRC32 only (`usr/bin/mkimage -l`, run by `swupgrd`) | image 4, part B: vendor `mkimage -l` rejects a modified image (`has corrupted data!`) but accepts it (rc=0, `Image Name: 3.7.1.17201`) once the plain CRC32s are recomputed — no key |

## References
- Firmware URL: https://download.discomp.cz/Siklu/fw/EH-1200_1200L_1200TL.ZIP
- Firmware ID: B11-12
- https://cwe.mitre.org/data/definitions/798.html, https://cwe.mitre.org/data/definitions/912.html
