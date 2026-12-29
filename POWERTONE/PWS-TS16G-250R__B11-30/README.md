# POWERTONE PWS-TS16G-250R — OS Command Injection in the Firmware Upgrade Web API (root RCE)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-78 (Improper Neutralization of Special Elements used in an OS Command) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `vmlinux-PWS-TS16G-250R_v2.03.09.lzma.bix` (v2.03.09; header model string `PWS-TS16G-250R-D_v2.03.09`) |
| SHA-256 | `29a4faba726c62e6d2f8541a5a636ea9e27181211e393478273da3bcb6f6c790` |
| Vendor | POWERTONE (OEM chain AetTek / Realtek MSDK 4.8.5p1) |
| Firmware ID | B11-30 |
| Report date | 2026-12-28 |

## CVE Submission Summary

An OS command injection in the TFTP firmware-upgrade web API allows an authenticated web API client to execute arbitrary commands as root on the switch. The root cause and runtime behavior were confirmed both in the unmodified vendor binaries and in full-system QEMU emulation.

- **Affected Product & Firmware**: POWERTONE PWS-TS16G-250R, firmware v2.03.09 (`vmlinux-PWS-TS16G-250R_v2.03.09.lzma.bix`).
- **Vulnerability Type & CWE**: CWE-78 OS command injection; CVSS 3.1 8.8 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `/home/web/api/firmware_upgrade.cgi` (`api_fw_upgrade_form_resp`) via `sal_tftp_fwImage_download` (`libsal.so.0.0` 0x3c1c4) and its `system()` call at 0x3c324.
- **Attack Vector & Preconditions**: Network HTTP POST to `/api/firmware_upgrade.cgi` with a valid IP/browser-class API session (default `admin`/`admin` available; session check requires no cookie or token).
- **Confirmed Impact**: Arbitrary command execution with `Uid: 0` (`root`), demonstrated by marker output and termination of `lighttpd` in emulation.

## Summary

The TFTP firmware-upgrade endpoint `POST /home/web/api/firmware_upgrade.cgi` of the POWERTONE PWS-TS16G-250R managed switch reads the JSON field `system.firmware.upgrade_url`, splits it into a host part and a file name, and passes the host part — without any validation — into `system("tftp -g -l %s -r %s %s 1> /dev/null 2> /dev/null")`. The web server (lighttpd 1.4.55) and its CGI children run as root, so every shell metacharacter in the host part is executed as root on the device. The flaw was confirmed statically in the shipped binaries and dynamically in a full-system QEMU emulation of the vendor rootfs.

Attacker model: a client that passes the web API session check. That check is bound only to the source IP address and a coarse browser class (no cookie, no token), and the firmware's default-configuration initializer creates the account `admin`/`admin` with privilege 15 — both verified in the emulation.

## Vulnerability Details

### Image layout

`SMRT` header (64 bytes: magic, header CRC32 at +0x04, payload length 0x00B33F89 at +0x0c, payload CRC32 0xB566BE58 at +0x18, version 05 05 02 03, model string) → LZMA payload → gzip'd SVR4 cpio initramfs (busybox, `/etc`, symlinks into `/sqfs`) → `sqfs.img` (SquashFS 4.0/xz, mounted as `/sqfs`: `/bin/lighttpd`, `/bin/polld`, `/home/web`, `/lib`). MIPS32 big-endian, uClibc 0.9.33, device kernel Linux 3.18.24.

### The injection

`/home/web/api/firmware_upgrade.cgi` (ELF32 MSB MIPS, not stripped):

1. `main` (0x400bd0) emits `Access-Control-Allow-Origin: *`, calls `cgi_util_api_session_check_ex` (0x400c54) and then `api_fw_upgrade_form_resp` (0x401154).
2. `upgrade_url` is copied into a 256-byte stack buffer (`strncpy` at 0x401824); URLs shorter than 10 bytes are rejected (0x4018f8).
3. `strchr(url + 7, '/')` (0x4019d0) — the code expects the `tftp://` prefix that the web UI prepends (`HtmlApp.protocol_tftp()` returns `"tftp://"`). Everything between offset 7 and the first `/` is the host; it is copied with `strncpy` at 0x401a50 into `sp+0x668` and is **not validated in any way**.
4. Only the file name (after the first `/`, at most 128 bytes) is filtered, by `sal_util_string_chk(name, 1, 0, 0)` at 0x401a9c (`libsal.so.0.0` 0x2c0b8): it rejects bytes outside 0x20–0x7E and `? " \ | / * : < =`; `;`, `$`, `>`, `&`, `#`, backticks, `{`, and spaces pass. The host string is never passed through this filter.
5. `sal_tftp_fwImage_download("/tmp/tmp_vmlinux.bix", name, host)` (0x401e18) → `libsal.so.0.0` 0x3c1c4. The function escapes only `(` and `)` — and only in the file name (0x3c280–0x3c2c0) — then builds the command with `sprintf(cmd, "tftp -g -l %s -r %s %s 1> /dev/null 2> /dev/null", local, name, host)` (0x3c30c, format string at libsal 0x60968) and runs it with `system(cmd)` (`jalr` at 0x3c324, `lw $t9` at 0x3c31c).
6. When the download fails, the same host string is embedded a second time into a console message that is again handed to `system()` (0x401e88).

After a successful download, `sal_tftp_fwImage_download` calls `sal_sys_fwImageCrc32_check()` (libsal 0x3c38c) before the caller writes flash; firmware integrity relies on CRC32 and a model string rather than cryptographic signature verification.

![image](image/1.png)

![image](image/2.png)

![image](image/3.png)

The lighttpd configuration that `polld` writes at boot (`/etc/lighttpd.conf`, template strings at `polld` 0x70440–0x7064c) contains no `server.username`, so lighttpd and the CGI processes run as root (confirmed in the emulation: `Uid: 0`).

Side observation: the `sprintf` target is a 256-byte stack buffer, while the fixed text plus host (≤255) and file name (≤128) can reach about 440 bytes.

### Session model

`cgi_util_api_session_check_ex` (`libcgiutil.so.0.0` 0x3888) reads `REMOTE_ADDR` and `ACCESS_TYPE`, builds the path `/tmp/apiLogin_info_webapi_<client-ip>_<browser-class>` (class from `cgi_util_session_userAgent_get`: 1 Chrome, 2 Firefox, 3 MSIE/Trident, 4 Safari, 5 other) and accepts the request when that file exists and has not timed out. No cookie, token or CSRF nonce is involved.

## Proof of Concept

1. Log in: `POST /api/login.cgi` with `{"login":{"username":"admin","password":"admin","user_ip":"8.8.8.8","sessid":"8825252"}}` (the session is now bound to the source IP and browser class).
2. Send `POST /api/firmware_upgrade.cgi` with `{"system":{"firmware":{"upgrade_url":"tftp://<host>;<command>;/<file>"}}}`.
3. `<command>` runs as root. The host part must not contain `/`, so a command that needs an absolute path builds it with a command substitution, e.g. `$(busybox echo -e "\x2ftmp\x2fx")`.

`poc/poc_firmware_upgrade_cmdinj.py` implements steps 1–2 over raw HTTP.

![image](image/4_emulation.png)

## Impact

Arbitrary command execution as root on the switch: complete loss of confidentiality, integrity and availability of the device and of the traffic it carries (configuration, VLAN/ACL changes, traffic interception, reboot). Because the update chain verifies nothing beyond magic + CRC32 + model string, an attacker can also install a persistent malicious firmware image. With the IP-bound session, the default account and `Access-Control-Allow-Origin: *`, the same sink is plausibly reachable by an attacker who can spoof the administrator's address on the LAN, or by a web page visited by a logged-in administrator (the browser's own IP and User-Agent satisfy the session check; confirmed at the HTTP level by a cookie-less request with a foreign `Origin` header being accepted).

## Suggested Remediation

1. Do not build a shell command from user input: validate the host against a strict address/hostname whitelist and invoke the TFTP client with an argument vector (`execve`) or a library call; remove or sanitize the second `system()` that embeds the host in the error message.
2. Run lighttpd and the CGI programs as an unprivileged user and confine the upgrade to a small privileged helper.
3. Replace the IP/browser-class session with an unpredictable session token, add CSRF protection, and remove the factory `admin`/`admin` account (force a password change at first boot).
4. Add cryptographic signature verification to the firmware update chain (currently CRC32 only).

## Emulation Verification

- Level: full-system QEMU (`qemu-system-mipsel -M malta -cpu 24Kf -m 256`, MIPS32 big-endian guest, harness kernel `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`), IotAgentQemu `FamilyLiveRuntime`.
- Rootfs: initramfs + `sqfs.img` unpacked under `/sqfs` exactly as the initramfs symlinks expect; all binaries are the unmodified vendor files.
- Command: `cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python <report_dir>/poc/emu/emu_drive.py --rootfs <merged_rootfs> --steps <report_dir>/poc/emu/steps.json` (details in `poc/emu/README.md`).

Observed on the emulated device (real captured output in the screenshots):

- Before any login the upgrade request is rejected: `{"status":"error","message":"Wrong username or password!"}`.
- `admin`/`admin` logs in (`"login ok."`); a wrong password is rejected.
- The injection request — **no Cookie header**, `Origin: http://evil.example`, Chrome `User-Agent` — is accepted and processed. The serial console shows `tftpArgv_get: [616]filename[x.bix] host[1.2.3.4;busybox echo RCE-PROOF > …]` and the marker `RCE-PROOF` (printed three times: the host string reaches more than one `system()` call).
- The injected `busybox cat /proc/self/status > /tmp/s` leaves `Name: busybox`, `Uid: 0 0 0 0`, `Gid: 0 0 0 0` — the command ran as root.
- A second payload, `tftp://1.2.3.4;busybox killall -9 lighttpd;/x.bix`, kills the web server (0-byte response, subsequent `GET /login.html` fails, no `lighttpd` process).
- The same request with a Firefox `User-Agent` after the Chrome login is rejected, confirming the (IP, browser-class) session binding.

![image](image/5_emulation.png)

## References

- Firmware URL: https://data.nag.wiki/POWERTONE/Firmware/Web%20Smart%202024/PWS-TS16G-250R/vmlinux-PWS-TS16G-250R_v2.03.09.lzma.bix
- Firmware ID: B11-30
