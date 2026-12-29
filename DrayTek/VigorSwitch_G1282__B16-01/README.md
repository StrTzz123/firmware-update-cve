# DrayTek VigorSwitch G1282 — MFUU (dray_fwup) UDP service: TFTP file name command injection → root RCE (CWE-78) and path-traversal arbitrary file write (CWE-22)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-78 (OS Command Injection); CWE-22 (Path Traversal) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (`8.8` with `PR:N` when factory-default `admin/admin` is unchanged) |
| Affected firmware | `g1282_r0d0d52b_2912.all` (VigorSwitch G1282 v2.9.12, header version `2.9.12_RC1`) |
| SHA-256 | `3b4c45fd55259569137235f0045b9cb246a15c4c41e9ab8d427132c4cd8c394e` (zip); `6f9a57380bedafd1384994ffc1da791347623cbfe9222e78ca044995e30ba5ed` (`.all`) |
| Vendor | DrayTek |
| Firmware ID | B16-01 |
| Report date | 2026-12-28 |

## CVE Submission Summary

DrayTek VigorSwitch G1282 firmware v2.9.12 ships an always-on MFUU firmware-upload service (`dray_fwup`) that
passes the unsanitized TFTP file name to `system()` and builds file paths from it without traversal checks.
This allows an authenticated LAN-adjacent attacker (or unauthenticated attacker on factory-default credentials)
to execute arbitrary commands as root and write arbitrary files on the switch.

- **Affected Product & Firmware**: DrayTek VigorSwitch G1282, firmware `g1282_r0d0d52b_2912.all` (v2.9.12 / `2.9.12_RC1`)
- **Vulnerability Type & CWE**: OS Command Injection (CWE-78) and Path Traversal / Arbitrary File Write (CWE-22)
- **Vulnerable Component / Function**: MFUU service `/bin/mfuu` → `/sqfs/bin/oneTimeCall` (`mfuu_main` @ `0x4104c4`); `sprintf`/`system()` @ `0x410d1c`–`0x410d50` and WRQ handler `snprintf`/`open()` @ `0x411490`–`0x411508`
- **Attack Vector & Preconditions**: Adjacent network (UDP 56415 control / UDP 69 TFTP); requires knowledge of the admin password for the MD5 challenge (factory default `admin`/`admin`), CVSS 3.1 6.8 (`CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`)
- **Confirmed Impact**: Root command execution via shell metacharacters in the uploaded file name and arbitrary root file write via `../` traversal, confirmed under user-mode emulation of the unmodified vendor service binary.

## Summary

The VigorSwitch G1282 runs a vendor firmware-upload service called MFUU (`dray_fwup`) that is started by
`/etc/inittab` (`::respawn:/bin/mfuu`, line 15) and listens on UDP 56415 (control) and UDP 69 (TFTP) on all
addresses. After a challenge-response that only proves knowledge of the administrator password, the service
accepts a TFTP write request, stores the uploaded file under `/data/switch/files/` using the file name from the
request verbatim, and then runs `system("/bin/firmware_upgrade <file name>")` with that same, unsanitized name.
A file name containing shell metacharacters therefore yields arbitrary command execution as root; a file name
containing `../` yields an arbitrary root file write. The Web upload path of the same firmware filters exactly
these characters — the MFUU path does not. Dynamic execution of the unmodified vendor service under `qemu-mips`
confirmed root command injection and directory-escape file writes (see Emulation Verification).

## Vulnerability Details

### The service

`/bin/mfuu` → `/bin/oneTimeCall` → `/sqfs/bin/oneTimeCall` (310,720 bytes, MIPS32 big-endian, uClibc, stripped;
`mfuu_main` @ `0x4104c4`). It binds UDP 56415 (`0xDC5F`, `0x410530`–`0x410558`) and, after a successful
authentication, UDP 69 (`0x410af8`–`0x410b1c`), both with `sin_addr = 0.0.0.0`. No session, no rate limit.

### Authentication (attacker model)

1. Discovery: a UDP packet to port 56415 with opcode `0x80` at byte 1 and `DRAYTEK` at offset 4
   (`0x410e64`) returns IP, mask, the device MAC (offset `0x0c`), a 24-byte nonce (offset `0x2a`) and the
   model string, and arms a 3-second window (`alarm(3)`).
2. Authentication: opcode `0x82`, MAC at `0x0c`, and at `0x12` the hex MD5 of
   `"root:Vigor:" + <admin password> + <nonce>` (`sprintf` @ `0x4107f0`, format at `0x43fa58`; `MD5` @ `0x4108a8`;
   `strncmp(..., 0x20)` @ `0x41094c`–`0x41097c`). A mismatch prints `[dray_fwup]Password error!!!` (`0x411404`).

The password is the administrator password (read through `sal_sys_userInfo_get`, which decrypts the config
record). The factory default is `admin`/`admin` — `fds_sys_dfltAdminUsername_ret` (`libfds` `0x8388`) and
`fds_sys_dfltAdminPassword_ret` (`libfds` `0x83a0`) both return the string `"admin"` at `0x10ae4`. The attacker
model is therefore a LAN-adjacent attacker who knows the admin password (PR:H); on devices that still use the
factory default no privilege is needed at all.

![image](image/3.png)

### Command injection (CWE-78)

When the upload finishes (a data block shorter than 512 bytes), the only test applied to the file name is an
extension dispatch: `strrchr(name, '.')` @ `0x410cc0` — `.def` → `/bin/config_import %s -U`, `.cfg` →
`/bin/config_import %s`, everything else → `sprintf(cmd, "/bin/firmware_upgrade %s", name)` @ `0x410d1c`–`0x410d38`
(format string at `0x43fa80`) followed by `system(cmd)` @ `0x410d44`–`0x410d50`. `$20` is the raw TFTP file name.
No shell metacharacter is rejected, so `;`, `` ` ``, `|`, `&&`, `$( )` or a newline in the file name execute
arbitrary commands as root. If `system()` returns 0 the service also runs `system("reboot")` @ `0x410dd0`.

![image](image/1.png)

### Path traversal (CWE-22)

The WRQ handler (`0x411490`) copies the file name (`strlen`/`calloc`/`strcpy`), builds
`snprintf(path, 0x12b, "/data/switch/files/%s", name)` @ `0x4114d8`–`0x4114f0` (format at `0x43f1f8`) and
`open(path, O_WRONLY|O_CREAT|O_TRUNC, 0644)` @ `0x4114f8`–`0x411508`. Neither `..` nor `/` is filtered, so any
root-writable path on the device can be created or truncated with attacker-controlled content (for example
`/mnt/startup-config` or an `authorized_keys` file), which gives persistence.

![image](image/2.png)

### Contrast: the Web upload path filters the same input

`/www/cgi-bin/mainfunction.cgi` (`sysreboot`, `0x411e5c`–`0x411f6c`) applies a character denylist rejecting
`'`, `"`, `<`, `;`, `,`, `$`, `&`, `%` and `..` (`0x411e5c`–`0x411f54`) before calling
`system("/bin/firmware_upgrade '%s'")` (`0x42ebe4`), and otherwise branches to `0x411f5c`–`0x411f6c` to
invoke `system("echo 'Invalid input'")` (string at `0x42eb78`). The MFUU service has no equivalent filter.

![image](image/4.png)

## Proof of Concept

`poc/mfuu_poc.py` (Python 3 standard library) implements the protocol:

1. `python3 poc/mfuu_poc.py --host <switch-ip> --password admin --filename 'poc.all;id > /tmp/mfuu_id;touch /tmp/mfuu_pwned'`
   sends the discovery packet to UDP 56415 and reads MAC and nonce from the reply;
2. it answers the MD5 challenge with the admin password;
3. it sends a TFTP WRQ with the crafted file name to UDP 69 and receives ACK(0);
4. it sends one short DATA block and receives ACK(1) — the device then executes
   `/bin/firmware_upgrade poc.all;id > /tmp/mfuu_id;touch /tmp/mfuu_pwned`.

The script has only been run against the emulated service (see Emulation Verification); no physical device was
contacted.

## Impact

An attacker on the management network who knows the admin password (the factory default is `admin`/`admin`)
obtains arbitrary root command execution on the switch through a service that is enabled by default, without a
Web session and without any of the Web UI's input filtering. Root code execution on a managed switch means
persistent device compromise, interception or manipulation of all switched traffic, and a foothold for lateral
movement. The path traversal independently allows arbitrary root file writes (persistent backdoor). Note that
the firmware update chain itself has no cryptographic signature verification (CRC32 and model checks only), so a
planted image is accepted as well.

## Suggested Remediation

1. Never pass the network-supplied file name to a shell. Execute the updater with `execve()` and an argument
   vector, and enforce a strict character allow-list (`[A-Za-z0-9._-]` with a fixed extension — stricter than
   the Web CGI's character denylist).
2. Reject `/` and `..` in the file name and open the upload with `openat(dirfd, name, O_NOFOLLOW | O_CREAT | O_EXCL)`
   relative to `/data/switch/files`.
3. Restrict the service: bind it to the management VLAN only or disable it by default, and replace the replayable
   MD5 challenge (no rate limit, no lock-out) with an authenticated management session.

## Emulation Verification

**qemu-user component emulation** (`qemu-mips` 10.2.1, MIPS32 big-endian). The vendor `rootfs` (initramfs plus
the `qshs` application partition unpacked into `_work/rootfs`, with `poc/mfuu_emu_shim.c` cross-compiled as
`_work/rootfs/lib/mfuu_emu_shim.so`) was used as the `-L` prefix (in the captured screenshots the driver script
was invoked under its working name `emu_run.sh`, packaged here as `poc/emu_user_mode.sh`):

```
unshare -rn --fork --pid sh poc/emu_user_mode.sh admin upload
# inside: script -q -c "bwrap --unshare-pid --dev-bind / / qemu-mips -strace -E LD_PRELOAD=/lib/mfuu_emu_shim.so -L <rootfs> <rootfs>/bin/mfuu" /dev/null
#         python3 poc/mfuu_poc.py --host 127.0.0.1 --password admin --filename 'poc.all;touch mfuu_pwned;id > mfuu_id;false'
```

The user namespace runs the service as uid 0 (as on the device), the network namespace contains only loopback,
and the PID namespace removes every process afterwards. Observed results (raw logs in `poc/emu_evidence/`):

* discovery reply on UDP 56415, then `auth accepted with password 'admin', reply=00 82 00 05 01`; a wrong
  password gives `[dray_fwup]Password error!!!` (`run2_wrong_password_mfuu_stdout.log`);
* `open("/data/switch/files/poc.all;touch mfuu_pwned;id > mfuu_id;false",O_WRONLY|O_CREAT|O_TRUNC,0644) = 4`,
  `write(4,0x10002104,16) = 16`, `fork()`, and
  `execve("/bin/sh",{"sh","-c","/bin/firmware_upgrade poc.all;touch mfuu_pwned;id > mfuu_id;false",NULL})`;
* the injected commands ran as root: `/tmp/mfuu_pwned` was created and `/tmp/mfuu_id` contains
  `uid=0(root) gid=0(root) ...`.

![image](image/5_emulation.png)

A second run with the file name `../../../tmp/traversal_pwned` showed
`open("/data/switch/files/../../../tmp/traversal_pwned",O_WRONLY|O_CREAT|O_TRUNC,0644) = 4` and created
`/tmp/traversal_pwned` outside the upload directory.

![image](image/6_emulation_traversal.png)

Emulation setup (the vendor firmware binaries themselves were not modified):

* `poc/mfuu_emu_shim.c` (preloaded) supplies two environment-dependent `libsal` values: `sal_sys_macAddr_get`
  (which on hardware reads the switch MAC via `/dev/ski`) and `sal_sys_userInfo_get` (which reads the encrypted
  `/mnt/record` config record). They return a fixed MAC and the password `admin`. The shim does not touch
  `mfuu_main`; the authentication, WRQ handling, path construction, and `system()` call are the vendor's own code.
* Minimal runtime environment files (`/proc/model` set to `G1282`, `/var/status_system_interface`, writable `/var`)
  were provided, and the upload target path was pre-created so qemu-user maps it into the rootfs prefix.
* The payload ends with `false` so `system()` returns non-zero and the follow-up `system("reboot")` is skipped.

## References

- Firmware URL: https://fw.draytek.com.tw/VigorSwitch%20G1282/Firmware/v2.9.12/VigorSwitch%20G1282_v2.9.12.zip
- Firmware ID: B16-01
