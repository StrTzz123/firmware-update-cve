# C-Data FD704GW-DAG-Z760 — Hard-coded vendor credential in `telnet.gch` lets an unauthenticated client switch the telnet service (`TS_Enable`)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials); related: CWE-306 (Missing Authentication for Critical Function), CWE-862 (Missing Authorization) |
| CVSS 3.1 | 5.3 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:L/A:N` (unauthenticated enabling/disabling of the telnet service; the escalation path in Impact is not verified and not scored) |
| Affected firmware | `ZTE128_EGX_Z_HGU_V1.0.9_210304_1707_X169_SNand_WB.bin` (V1.0.9, header build time 20210304170702, platform string `ZXIC CDTSNAND128H UNI V1.0.9`) |
| SHA-256 | `6849c5c9abdd658678645131d6b8e34511f9d356e4a150f63b080a791103dac1` (28,218,576 bytes) |
| Vendor | C-Data (ZTE-derived ZXIC ONT firmware; web server banner `Mini web server 2.0 CDATA corp 2017.`) |
| Firmware ID | B13-23 |
| Report date | 2026-12-29 (CST) |

## Summary
The web UI of the C-Data FD704GW-DAG-Z760 ONT (firmware V1.0.9) ships a hidden page, `/home/httpd/telnet.gch`, that
turns the device's telnet service on or off. The page is dispatched by the vendor `httpd` **before any login** and it
authenticates the request with a fixed vendor credential compiled into the page: user `CMCCAdmin`, password
`aDm8H%MdA`. No administrator can change this credential and no session, right or CSRF token is required, so any
client that can reach the web UI can set the telnet flag `OBJ_TSERVER_CONF_ID.IGD.AU1.TS_Enable` to 1 (or 0).
This was reproduced in full-system QEMU against the unmodified vendor `httpd`: one GET without any cookie returns
`TelnetSet Success!` for the hard-coded password and `Sorry,Your input is error,please Check!` for anything else.

## Vulnerability Details
**Where the credential is.** `home/httpd/telnet.gch` (2283 bytes, sha256 `7cdec61355b68e659b7f1667adc34bacf53762500738f53c7828ecc89cd947cb`)
is a server-side script of the `.gch` engine built into `bin/httpd` (sha256 `526e5663992d606dd13ccbe04c70e945eb883978ff7b8e2f979333abbd29a6ab`).
It parses three parameters `usr`, `psw`, `cmd` out of the environment variable `REDIRECT_SCRIPT` (lines 4-51), loads the
configured admin and user accounts from the configuration DB (lines 57-68) and then compares the supplied password
(line 75, file offset 0x5fb; user name at line 72, offset 0x584):

`if((psw != "aDm8H%MdA" && psw != passAdmin)){ flag = -1; }`

i.e. the request is accepted when the password is **either** the configured admin password **or** the fixed string
`aDm8H%MdA`. If it is, lines 87-94 write `TS_Enable = cmd` (plus `Wan_Enable = 0`, `Lan_Enable = 0`) to
`OBJ_TSERVER_CONF_ID / IGD.AU1` and the page prints `TelnetSet Success!` (lines 98-105). A search of every file in the
rootfs finds the two strings only in this page.

![image](image/1.png)

**Why no login is needed.** `httpd` routes page requests through the dispatcher `home/httpd/public/index.gch`
(sha256 `719c6782d14cbff85c474e7ebc6e16711717305a966c2360ade78203f71876bc`). In `script_do_script` (0x956b8) it copies the
requested page name into the environment variable `REDIRECT_SCRIPT` (0x95c98 -> 0x95cec -> `setenv` wrapper at 0x95d0c)
and then interprets `public/index.gch`, whose `switch` imports `telnet.gch` in the first group, the one **without** the
`Right == 1` test that guards the second group (lines 60-70).

![image](image/2.png)

![image](image/5.png)

Because `REDIRECT_SCRIPT` is the page name, the parameters have to travel in the URL *path*: `index.gch` lines 5-9 map
any page name containing `&telnet.gch` to `telnet.gch`, and `telnet.gch` then parses the leading
`usr=...&psw=...&cmd=...` of that same string. The classic ZTE form `/telnet.gch?usr=CMCCAdmin&psw=aDm8H%25MdA&cmd=1`
does **not** work on this build: `REDIRECT_SCRIPT` is just `telnet.gch`, the parser reaches line 22 with an unassigned
variable and `httpd` answers `500 Internal Error` / `Error 1010 before [Ln = 22, Col = 29] on file 'telnet.gch'.`
(observed in emulation). The working request is:

```
GET /usr=CMCCAdmin&psw=aDm8H%25MdA&cmd=1&telnet.gch HTTP/1.1
Host: <device>
```

Both the encoded (`%25`) and the literal `%` forms are accepted. `TS_Enable` is the flag consumed by the vendor telnet
daemon `bin/telnetd` (strings `TS_Enable`, `Wan_Enable`, `Lan_Enable`, `RunTelnetd`, `StopTelnetd`).

## Proof of Concept
`poc/poc.sh <host> [cmd]` sends two plain GETs (no cookie, no token); `cmd` is `1` (enable) or `0` (disable).

```sh
curl --path-as-is -i 'http://<device>/usr=CMCCAdmin&psw=aDm8H%25MdA&cmd=1&telnet.gch'   # -> TelnetSet Success!
curl --path-as-is -i 'http://<device>/usr=CMCCAdmin&psw=WrongPass123&cmd=1&telnet.gch'   # control -> Sorry,...
```

![image](image/3_emulation.png)

## Emulation Verification
- **Level:** full-system QEMU (`user_mode` was not used). Target: ARMv7 little-endian, soft-float, uClibc (armel).
- **How:** the UBI area of the firmware (offset 3,842,992, 24,117,248 bytes, sha256 `8453c7ca…`) is extracted with
  `ubireader` and rebuilt as a newc initramfs; the guest is booted with the Debian armmp kernel and then runs the vendor
  `/init`, BusyBox `init`/`inittab`, `rcS` and userland. Scripts and captured output: `poc/emu/` (`run.sh`, `runvm.py`,
  `evidence/{poc,ab,ab3,ab4}/`: QEMU argv, curl requests/responses, guest console, `run.json`).
- **Command:** `bash poc/emu/run.sh <scratch> ubi.bin poc` — boots once for ~90 s
  `qemu-system-arm -M virt,highmem=off -accel tcg -cpu cortex-a15 -m 512M -smp 2 -no-reboot -kernel vmlinuz-6.1.0-50-armmp -initrd root.cpio.gz -append 'console=ttyAMA0,115200 rdinit=/lab/early panic=-1 labmode=poc' -netdev user,id=n0,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:<port>-192.168.101.1:80 -device virtio-net-device,netdev=n0`,
  then `curl --path-as-is -i http://127.0.0.1:<port><path>` for each probe. No vendor binary or page was modified.
- **Lab prerequisites (RAM initramfs only):** `rcS` without the two board-driver script directories, without
  `fw_flashing -x /dev/mtd10` and `setmac`, `pon_mode=8`; a stand-in `/var/tmp/cdt_custom.config` for the per-device
  data normally read from `/dev/mtd10`; a "board view" chroot supplying `/proc/capability/ponmode`; `iptables`/`ip6tables`
  stubs; `httpd` started by hand. The earlier attempt in `emulation_evidence/README_run.md` (BootFail, `httpd` exit 1)
  had the board view but not the config stand-in, and never got `httpd` running.
- **Observed (run `poc`, all GETs without any cookie):**

| Request | Status | Body |
|---|---|---|
| `/` | 200 | login page (9134 bytes) |
| `/usr=CMCCAdmin&psw=aDm8H%25MdA&cmd=1&telnet.gch` (and the literal `%` form) | 200 | `<H2>TelnetSet Success!</H2>` |
| `/usr=CMCCAdmin&psw=WrongPass123&cmd=1&telnet.gch` (control) | 200 | `<H2>Sorry,Your input is error,please Check!</H2>` |
| `/telnet.gch?usr=CMCCAdmin&psw=aDm8H%25MdA&cmd=1` | 500 | `Error 1010 before [Ln = 22, Col = 29] on file 'telnet.gch'.` |
| `/getpage.gch?pid=1002&nextpage=telnet.gch&usr=…` | 200 | logout form, `logout_from = login_timeout` (normal pages need a session) |
| `/nonexistent.gch` | 404 | `404 Not Found` |

- **Guest console:** the vendor trace of the same requests, `[webd gch:telnet.gch  Line: 52] ****************************usr=CMCCAdmin psw=aDm8H%MdA cmd=1`
  (lines 52, 70, 74 — the `log_gch` calls of the page), followed by the same three lines with `psw=WrongPass123`.
  `sha256sum` inside the guest lists the unmodified `httpd`, `telnetd`, `telnet.gch` and `index.gch`.

![image](image/4_emulation.png)

- **Not observed / limitations:** the effect on the telnet daemon could not be tied to the request in emulation. In runs
  `ab`, `ab3` and `ab4` the vendor `bin/telnetd` listened on `0.0.0.0:23` in every state — before any request, after the
  control request, and when it was restarted after `cmd=0` and after `cmd=1` (`TS_Enable` defaults to `1` in
  `etc/db_tbl_def.xml:2079`). Port state is therefore **not** a usable readback of the flag here; what is proven is the
  credential check and the success branch, not a telnet session. Also not verified: WAN-side reachability of the web UI,
  and what the telnet login (`Login:`/`Password:` -> `/bin/cliagent`, `SwitchToShell` in `bin/telnetd`) yields.

## Impact
An unauthenticated client that can reach the management web UI (subscriber LAN by default; the server binds
`0.0.0.0:80` and `8000`) can switch the telnet service flag with a vendor-wide fixed password, including re-enabling
telnet on units where the operator or ISP has disabled it. The change needs no administrator password, so it is a
missing-authorization bypass of the normal "telnet server" settings page (`tserver_cfg_gch.gch`, which is only
reached through the session-protected `getpage.gch?pid=1002…` path). First-order impact is an unauthorized, persistent security-configuration change (CVSS I:L). If the
telnet login of a given unit accepts default or otherwise known credentials, the same attacker reaches the vendor CLI
(`cliagent`, with a `SwitchToShell` branch) as root — this second step was not verified and is not included in the
score. Side effect: the page logs the submitted `psw` in clear text (`log_gch`, lines 52/70/74), including an
administrator password when the real admin account is used.

## Suggested Remediation
1. Remove `telnet.gch` and the `&telnet.gch` alias in `public/index.gch` from production firmware; if a remote telnet
   toggle is still required, put it behind the authenticated admin session and CSRF token like `tserver_cfg_gch.gch`.
2. Do not ship fixed credentials. Any support access must be per-device, revocable and not compiled into a page.
3. Drop the `log_gch` lines that print passwords, and have `telnetd` bind to the LAN side only by default.

## Verification notes
- Re-extracted the rootfs from the firmware with `ubireader` (fresh copy) and re-verified: `telnet.gch` lines 72/75/89
  and offsets 0x584/0x5fb/0x6b1, `index.gch` lines 3-9 and 52-70, file hashes above — **consistent** with the analysis
  report (`analysis_batch_13/runs/B13-23/report.md`, issue 2).
- **Correction 1 (attacker model):** the report assumed "any logged-in low-privilege `user` session (or CSRF)".
  Emulation shows no session at all is needed: the request succeeds with no cookie, while `getpage.gch?pid=1002…`
  returns the login-timeout page.
- **Correction 2 (PoC URL):** the query-string form `telnet.gch?usr=…` of the report/queue note returns HTTP 500 on
  this build (see above); the parameters must be in the page name: `/usr=…&psw=…&cmd=…&telnet.gch`.
- **Correction 3 (issue 4 of the analysis report):** `script_do_script` 0x956b8 *is* called, by `BL` at 0x8c9c0, and its
  `pid` switch (0x95854-0x9589c) routes `pid=700` to 0x9599c and `pid=701` to the command handler at 0x959f0. Side
  observation without a session: `GET /getpage.gch?pid=701` -> 200 with an empty body, `pid=700` -> connection closed
  without a response (`httpd` stayed up). Not analysed here; deserves a separate review.
- The report's assumption that the telnet login could be upgraded to command execution through the root hash in
  `/etc/passwd` is unproven; `bin/telnetd` contains no `/etc/passwd` path and was not tested beyond its listener.
- The first (interrupted) run of this job left only `image/1.png` usable (kept, content re-checked); the leftover
  extraction had been contaminated by qemu-user experiments, so everything else was regenerated from the fresh copy.

## References
- Firmware URL: ftp://ftp.ufanet.ru/pub/firmware/C-Data/ONT%20FD704GW-DAG-Z760/ZTE128_EGX_Z_HGU_V1.0.9_210304_1707_X169_SNand_WB.bin
- Firmware ID: B13-23 (analysis: `analysis_batch_13/runs/B13-23/report.md`, issue 2, `OTHER_AUTH` / `cve_candidate: yes`)
- Emulation records: `poc/emu/evidence/` (this report), `emulation_evidence/README_run.md` (earlier attempt, web server not up)
