# DrayTek VigorAP 918R — Factory Default Credentials `admin/admin` Expose an Unsigned Firmware Update Chain

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1392 (Use of Default Credentials) — chained with CWE-345 / CWE-494 (firmware authenticity not verified: CRC32 only) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `VigorAP 918R_v1.4.9.zip` → `ap918_g1719_3fb086fe63_149.all` (v1.4.9, build `1.4.9_RC1`) |
| SHA-256 | `bd604fb4de4bc24a2fd6399bd2d2a0f6f34d9ae4911fc071244f9e18de0f6b87` |
| Vendor | DrayTek |
| Firmware ID | B12-09 |
| Report date | 2026-12-28 |

## Summary
The VigorAP 918R firmware ships a single administrator account whose credentials are fixed in the
factory-default NVRAM profile: `Login=admin`, `Password=admin`. The vendor web server `/bin/goahead`
authenticates `POST /goform/wlogin` by comparing the submitted values with these NVRAM entries using a
plain `strcmp()`, and nothing forces the password to be changed (the Quick Start Wizard only suggests it).
A LAN/WLAN-adjacent attacker who reaches a device still running with factory defaults therefore obtains
an authenticated administrator session (dynamically verified in QEMU) and can reach the web management
interface — whose firmware-upgrade handler `/cgi-bin/upload.cgi` is shown by static binary analysis to
accept any uImage with a valid CRC32 and write it to flash without any cryptographic signature check. The
same default password is also re-applied after every web firmware upgrade.

## Vulnerability Details

**1. Hard-coded factory default credentials.** `etc_ro/Wireless/RT2860AP/RT2860_default_vlan` (SquashFS
volume `ubi_rootfs`) is the NVRAM profile loaded on a blank `Config` partition. It fixes the only
administrative account, the management address (`192.168.1.2`) and the web ports:

![image](image/1.png)

The profile is not only used at first boot: `/cgi-bin/upload.cgi` resets NVRAM to it after a firmware
image is written (`ralink_init clear 2860`, `ralink_init renew 2860 /etc_ro/Wireless/RT2860AP/RT2860_default_vlan`,
`rm -rf /overlay/*` — rodata `0x12ec0`/`0x12ed8`/`0x12f20`, referenced at `0x12490`–`0x124a8`), so an
administrator-chosen password is discarded again on every web upgrade.

**2. The login handler compares against NVRAM in plain text.** The page `etc_ro/web/login.asp` posts
`sUserName` / `sSysPass` to `/goform/wlogin` (`etc_ro/lighttpd/www/vendor/dist/js/login.min.js`). In
`bin/goahead` the form handler at `0x777f4` reads both fields, fetches NVRAM `Login` and `Password`
through `nvram_bufget()`, requires `strcmp(sUserName, Login) == 0` and then calls the password helper
`sub_386bc`, which — in the default mode (`pw_hash_en=0`, default profile line 289; the alternative
branch needs a 16-byte `hash_admin_salt`) — returns success on
`strcmp(nvram Password, sSysPass) == 0` (`0x387dc`). With the factory values, `admin` / `admin` is
accepted; the only additional condition is that the request carries the headers the login page's
JavaScript sends (`Referer`, `Origin`, `X-Requested-With`), which every browser supplies:

![image](image/2.png)

**3. No enforced password change.** `display_wizard=1` (default profile line 282) only makes
`home_frame.asp` open the Quick Start Wizard, whose step `adm/wizard_adminpass.asp` asks for an admin
password; the first-login reminder (`getFirstTimeLoginFlag`, `home_frame.asp:22,199`) is likewise
client-side script. The login handler contains no branch that rejects the default password (the binary
has no comparison against a literal `admin` password), and the default-password session is delivered
the admin pages — with a fresh default-password session the requested admin page was delivered
together with a `Location: /adm/adminpwd.asp` reminder header (observed in emulation, see below).

**4. Why default credentials matter here: the upgrade chain is unsigned.** `etc_ro/web/adm/upload_firmware.asp:207`
posts to `/cgi-bin/upload.cgi`. Its image check is the legacy uImage test only — magic `0x27051956`
(`upload.cgi` `0x116cc`–`0x116d4`), header CRC32, data CRC32, partition size — after which the bytes
are written with `mtd erase firmware` / `dd if=%s ibs=1 skip=%d | mtd write - firmware`. The binary links
only `libc`/`libgcc` (no crypto library) and contains no signature primitive; CRC32 is recomputable by
anyone, so an attacker-supplied image passes:

![image](image/3.png)

`etc/init.d/drayRC:28-31` starts `goahead` and then runs `iptables -F` (stock firewall disabled), i.e.
the management interface is reachable without filtering from the LAN side.

**Other entry points that trust the same NVRAM password** (static, not exercised dynamically):
`bin/dray_fwup` — the DrayTek FUU/MFUU upgrade agent that `sbin/lan.sh:21-22` starts (UDP 138/67
according to the earlier analysis) — builds its authenticator string from `nvram_get 2860 Password`
as `root:Vigor:%s` (`dray_fwup` `0x13bb4`, `0x13bec`) and compares its digest with the UDP payload;
the AP-management push endpoint `/goform/setFwbyApm` validates the form fields `Login`/`Password`
(`goahead` `0x26784`/`0x26798`, `"APM Unauthorized"` at `0x26824`).

**Attacker model / preconditions.** The device still uses the factory default profile (unconfigured
device, device re-set by an upgrade, or device reset to factory). The attacker is on the same LAN or
WLAN segment (`br0`, default `192.168.1.2/24`) and sends two HTTP requests. No user interaction, no
prior credentials.

## Proof of Concept
`poc/poc.sh` (curl) performs steps 1–3; the transcript of a real run against the emulated device is
shown below.

1. `POST /goform/wlogin` with body `sUserName=admin&sSysPass=admin&isPC=1` and the headers a browser
   sends from the login page (`Content-Type: application/x-www-form-urlencoded`, `Referer:
   http://<device>/login.asp`, `Origin`, `X-Requested-With`; without these goahead answers `302
   /autherror2.asp`) →
   `HTTP 200`, `Set-Cookie: SESSION_ID_VIGOR=<24 hex characters>`.
2. `GET /adm/upload_firmware.asp` with `Cookie: SESSION_ID_VIGOR=…` → `HTTP 302 Found` with
   `Location: /adm/adminpwd.asp` (first-login password-change reminder; a browser following redirects
   lands on `/adm/adminpwd.asp`, which answers `200 OK`, as does `/home_frame.asp`), while the 8,589-byte
   302 response body itself contains the rendered admin "Firmware Upgrade" HTML form
   (`<form method="post" name="UploadFirmware" action="/cgi-bin/upload.cgi" enctype="multipart/form-data">`,
   `<input name="filename" … type="file">`).
3. Controls: without a session the same URL answers `302 → /login.asp`; a wrong password returns
   `Set-Cookie: SESSION_ID_VIGOR=\x02` (a single `0x02` control byte rather than a valid 24-hex token)
   and subsequent requests to `/adm/upload_firmware.asp` are rejected with `302 → /login.asp`.
4. Static analysis only (not executed dynamically in QEMU): `POST /cgi-bin/upload.cgi` with a uImage
   whose 64-byte header and data CRC32 fields are set consistently — statically shown to check only
   uImage magic + CRC32 + partition size before writing to the `firmware` MTD partition.

## Emulation Verification
**Level: full-system QEMU — status: `partially_confirmed`** (default-credential login and admin session verified dynamically; `upload.cgi` unsigned CRC32-only check verified statically) (`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512`, TCG, armel
guest). QEMU has no IPQ40xx machine, so the vendor kernel is not used: the vendor rootfs (SquashFS
volume `ubi_rootfs`) is packed unchanged as an initramfs and booted with the harness kernel
`vmlinuz-6.1.0-50-armmp`; vendor `/init`, `procd`, `/etc/rc.d/*` up to `S99drayRC` and `/bin/goahead`
run from the image. Scripts and raw logs: `poc/emu/` (`README.md`).

```sh
qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512 -smp 1 -nodefaults -display none \
  -monitor none -serial stdio -no-reboot -kernel ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp \
  -initrd firmware.cpio.gz -append 'console=ttyAMA0,115200 rdinit=/b12/init.sh rootfstype=ramfs loglevel=7 panic=0' \
  -netdev user,id=n0,restrict=on,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:<p>-192.168.1.15:80,... \
  -device virtio-net-device,netdev=n0,mac=52:54:00:12:34:56 ...
python3 poc/emu/poc_final.py <p> 192.168.1.15      # the requests below, one at a time
```

**Guest-environment adaptations** (all guest-side, no vendor file modified): RAM files plus an ioctl
shim stand in for the `Config`/`Factory`/`APPSBLENV` MTD partitions; `/data` is a tmpfs whose mount
source is `ubi0:data` (goahead starts with `df | grep ubi | grep data`, which is why the earlier
emulation record ended in `goahead terminate!!!`); a logging, blocking `reboot` stub is first in PATH
(`dray_fwup` calls `system("reboot")` in a loop in the emulated guest); the two extra NICs are named
`ath0`/`ath90` (goahead waits for them before serving); the guest's `udhcpc` leases `192.168.1.15`
from QEMU's DHCP server, so the port forward targets that address.

**Observed — serial console of the booted firmware** (factory NVRAM profile active, web server up):

![image](image/4_emulation.png)

**Observed — PoC over HTTP through the loopback port forward** (2026-12-28 19:53 CST, one boot):

![image](image/5_emulation.png)

| Static claim | Dynamic observation |
|---|---|
| NVRAM default `Login=admin` / `Password=admin` | vendor `nvram_get` in the booted guest prints `admin` / `admin` |
| Web UI on TCP 80/443 | `goahead` alive, `0.0.0.0:80` and `0.0.0.0:443 LISTEN`; `GET /login.asp` → 200 |
| Admin pages need a session | no cookie: `GET /adm/upload_firmware.asp` → `302 Location: /login.asp` |
| Default password accepted (plain `strcmp`) | `POST /goform/wlogin` admin/admin → `200`, `Set-Cookie: SESSION_ID_VIGOR=B7D290171C7E2C2E05586DAC` |
| That session is administrative | `GET /home_frame.asp` → `200 OK` (6008 B); `GET /adm/adminpwd.asp` → `200 OK` (11398 B); `GET /adm/upload_firmware.asp` → `HTTP 302 Found` (`Location: /adm/adminpwd.asp`) whose 8589-byte body delivers the "Firmware Upgrade" form (`action="/cgi-bin/upload.cgi"`, `name="filename"`) |
| Wrong password rejected | → `200` with `Set-Cookie: SESSION_ID_VIGOR=\x02` (single `0x02` byte, invalid token); `/adm/upload_firmware.asp` then answers `302 /login.asp` |
| First-login reminder behaviour | `/adm/upload_firmware.asp` emits `302 Location: /adm/adminpwd.asp` alongside the 8589-byte upgrade HTML body (whether `POST /cgi-bin/upload.cgi` requires changing the password first was not tested dynamically) |
| `upload.cgi` unsigned uImage validation & flash write | **Static verification only** (`0x116cc` magic + CRC32 checks; no `POST /cgi-bin/upload.cgi` sent in QEMU) |

**Not verified dynamically:** `POST /cgi-bin/upload.cgi` (neither its unsigned uImage validation path nor
whether the session can invoke it directly without first submitting `/adm/adminpwd.asp`, and no flash
write since the guest has no `firmware` MTD partition), HTTPS, the FUU/UDP and TR-069
paths, and U-Boot (not part of the image). The header requirement of the login form (removed together:
`Referer`, `Origin`, `X-Requested-With`; kept: `Referer`/`Origin` with a non-browser `User-Agent`) was
observed in the emulated guest only.

## Impact
An unauthenticated adjacent attacker on a factory-default device obtains an authenticated administrator
session (`admin/admin`, dynamically confirmed) — enabling password/configuration takeover and, based on
static analysis of `/cgi-bin/upload.cgi`, persistent compromise by flashing a modified image (CRC32 is
the only gate before `mtd write` to the
`firmware` and `hdr2` partitions; `upload_bootloader.cgi` contains the `mtd_write ... Bootloader` /
`... Factory` commands but no uImage magic constant and no check strings at all), plus full confidentiality impact over the
device configuration (WLAN keys, RADIUS/TLS keys, TR-069/ACS credentials) and availability (a bad
image bricks the AP). Because the upgrade handler restores the default profile, the condition returns
after each firmware upgrade.

## Suggested Remediation
1. Do not ship a universal default password: derive a per-device password (label/serial based) and
   enforce a server-side password change on first login — reject every non-login request while the
   stored password still equals the factory value, and stop resetting NVRAM to the default profile
   on firmware upgrade.
2. Sign firmware (and bootloader) images and verify the signature with a public key stored outside
   the upgrade path before anything is written to flash — in the CGI/updater and in U-Boot.
3. Rate-limit and lock out repeated logins, and keep the firewall rules for the management interface
   instead of `iptables -F` in `drayRC`.

## Verification notes
Everything below was re-derived from `VigorAP 918R_v1.4.9.zip` (SHA-256 as above) in this run; the
earlier batch analysis (`analysis_batch_12/runs/B12-09`) was used as a starting point.

| Item | Original report | Re-verification |
|---|---|---|
| Default profile | `RT2860_default_vlan:5-6` `Login=admin` / `Password=admin` | Confirmed at the same lines |
| Upload page | `upload_firmware.asp:207` (listed next to `cgi-bin/`) | Line 207 confirmed; the page lives in `/etc_ro/web/adm/`, not in `cgi-bin/` |
| Web login check | not localised (only "goahead requires the password") | Located: handler `0x777f4`, plaintext compare `0x387dc` (new) |
| `upload.cgi` checks | magic `0x116cc`, CRC strings, `/proc/mtd` `0x128dc`, `"firmware"` `0x12c0c` | Confirmed; strings at `0x12b2c`–`0x12c18`; binary links only `libgcc_s.so.1`, `libc.so.1` |
| `dray_fwup` / APM | `0x13bb4`, `0x13bec`; `0x26784`, `0x26798`, `0x26824` | Confirmed |
| Forced password change | open question | Answered: wizard/first-login prompt is UI-only (item 3) |
| Emulation (Codex evidence) | goahead exits with `goahead terminate!!!`, cause unknown | Cause found: `df \| grep ubi \| grep data` at `0x89f90`–`0x89fd4` (no UBI data volume in the guest) |
| Dynamic confirmation | none (login / upload never exercised) | New: full-system QEMU boot to a working goahead; admin/admin login, admin upgrade page and wrong-password control captured (Emulation Verification) |

Not verified: behaviour of the real bootloader (U-Boot is not part of the image), the FUU/UDP and
TR-069 paths, HTTPS, and a real flash write.

## References
- Firmware URL: https://fw.draytek.com.tw/VigorAP%20918R/Firmware/v1.4.9/VigorAP%20918R_v1.4.9.zip
- Firmware ID: B12-09
- CWE-1392: Use of Default Credentials
