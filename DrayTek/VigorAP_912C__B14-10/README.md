# DrayTek VigorAP 912C — Factory-default `admin`/`admin` exposes the APM firmware-push endpoint `POST /goform/setFwbyApm`, which flashes arbitrary bytes without any image validation

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1392 Use of Default Credentials (primary); CWE-345 Insufficient Verification of Data Authenticity (pushed image is never validated); CWE-798 (the same password is hard-coded in the image) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (device on factory defaults — see Impact) |
| Affected firmware | `VigorAP 912C_v1.4.15.zip` → `ap912c_g1765_1415.all` (VigorAP 912C v1.4.15, version strings `1.4.15` / `1.4.15_RC2` in `bin/goahead`) |
| SHA-256 | `9e4788a3112b7ef0383a17510923ab722d783e4da3b3ed653b288fbfbcf734a5` (zip); inner uImage `f4c85f69512c3482ed28e20e6594e1341918bed51fd935062c3b639ad7b0615b` |
| Vendor | DrayTek |
| Firmware ID | B14-10 |
| Report date | 2026-12-28 |

## Summary

The web server of the VigorAP 912C (`/bin/goahead`, running as the uid-0 account `admin`) exposes the form
`/goform/setFwbyApm`, used by DrayTek's APM (central management / mesh) feature to push firmware to an
access point. The handler base64-decodes the submitted `data` field, appends it to `/var/apmtempfw`
and, as soon as the announced length is complete, runs `mtd erase firmware` and
`dd if=/var/apmtempfw ibs=1 skip=<off> | mtd -n write - firmware`, followed by `reboot`. No image
magic, CRC, product, version or signature check is performed on this path. The only protections are
`apmc_en` (factory default `1`) and an HTTP Basic login with the administrator name and password —
which ship as `Login=admin` / `Password=admin`. A client on the LAN side of an access point that still
uses these defaults (or of any device whose admin password is known) can therefore replace the firmware
partition with arbitrary content and obtain persistent, full control of the device. This was confirmed
in full-system QEMU emulation: with `Authorization: Basic YWRtaW46YWRtaW4=` the emulated firmware
partition was erased and a 64 KiB plain-text "image" was written to it verbatim.

## Vulnerability Details

### 1. Handler without any content validation — `bin/goahead` `setFwbyApm` @0x460634

Registered by `websFormDefine("setFwbyApm", 0x460634)` at 0x465818-0x465824 (URL string at 0x480f48).

* `0x460670` — `atoi(nvram_bufget(0, "apmc_en")) == 0` → 403 "APM is disabled". Factory default is `apmc_en=1`.
* Form fields (`websGetVar`, default `""`): `fwlen` (total length), `fwtmplen` (length of this chunk),
  `fwsnum` (chunk counter, compared with the server counter at 0x4606fc; a mismatch only logs
  `setFwbyApm():5943: serial number error` and returns 500).
* `0x460a3c` — `b64_decode(data, buf, fwtmplen)`; `0x460a58` — `fopen("/var/apmtempfw", "a+")`;
  `0x460a74` — `fwrite(buf, 1, fwtmplen, f)`. Nothing else is checked.
* When `fwtmplen == fwlen` (`0x460a9c`) the staged file is re-parsed as a multipart body
  (`0x4607c0-0x460bdc`: searches `\r\n`, `content-disposition: form-data;`, `filename=`) only to
  compute the payload offset; then `system("killall dray_apm")`, `syslog("[APM] Do APM Firmware Upgrade.")`,
  `system("killall -<SIGRTMIN+2> goahead")` and the flash routine at `0x46091c`.
* Flash routine @`0x460424`: `system("mtd erase firmware")` (0x460460) and
  `system("dd if=%s ibs=1 skip=%d | mtd -n write - firmware > /dev/console 2>&1")` (0x460484). The
  `len` argument is not used — everything from the payload offset to the end of the file is written.
* On success: `system("dray_alert_event -sr \"Reboot AP (APM)\"")` and `system("sleep 3 && reboot &")`
  (string 0x490e84, call at 0x46096c) — the new image is activated unconditionally.

By contrast, the interactive web upload (`etc_ro/web/cgi-bin/upload.cgi`) at least checks the uImage
magic, header/data CRC32 and the product number (strings at 0x40278c, 0x4027ee, 0x40281a, 0x4027b8).
The APM path has none of these, and neither path verifies a vendor signature.

![image](image/1.png)

### 2. The only protection is an HTTP Basic login whose defaults are `admin` / `admin`

`websSecurityHandler` (`bin/goahead` @0x411d54) handles `/goform/setFwbyApm` in a dedicated block at
0x411f78-0x411fe8: the user name from the `Authorization: Basic` header is compared with nvram `Login`
(`strcmp` @0x411fc8) and the password with nvram `Password` (`0x41f248`: clear-text `strcmp` when
`pw_hash_en=0`, PBKDF2-HMAC-SHA256 against `hash_admin_pw` otherwise). Any mismatch gives
`401 APM Unauthorized`. No session or CSRF token is involved — and the credentials are
the factory ones written into nvram at every boot from `etc_ro/Wireless/RT2860AP/RT2860_default_vlan`
(`drayRC:81 check_load_default`): `Login=admin` (line 5), `Password=admin` (line 6), `apmc_en=1`
(line 209), `pw_hash_en=0` (line 353). The same password is the root-equivalent account in
`etc/passwd:1` (`admin:OmNauFZ7U.p3Y:0:0:…` = `crypt("admin")`), and `telnetd` (`drayRC:97`) and
`dropbear` listen on the LAN interface. The first-login setup wizard
(`etc_ro/web/adm/wizard_adminpass.asp`) is a browser-side prompt with a *cancel* button; nothing on the
server invalidates the default password.

![image](image/2.png)

## Proof of Concept

`poc/setFwbyApm_poc.py` (Python 3, stdlib only; `poc/README.md`):

```sh
python3 poc/setFwbyApm_poc.py --host 192.168.1.2 --check-only   # harmless: 401 / 401 / 401 / 500
python3 poc/setFwbyApm_poc.py --host 192.168.1.2 --size 65536   # flashes a 64 KiB text "image", AP reboots
```

Request sent (one chunk, `fwlen == fwtmplen`, `data` = url-encoded base64 of the multipart body shown
in `poc/README.md`; only the part after the blank line ends up in flash):

```
POST /goform/setFwbyApm HTTP/1.0
Host: 192.168.1.2
Content-Type: application/x-www-form-urlencoded
Authorization: Basic YWRtaW46YWRtaW4=
Content-Length: 87657

fwlen=65707&fwtmplen=65707&fwsnum=0&data=LS0tLS0tQjE0UG9DQm91bmRhcnk3ZDFlNWENCkNvbnRlbnQtRGlzcG9zaXRpb246IGZvcm0tZGF0YTsg...
```

## Emulation Verification

Level 1, full-system QEMU (`qemu-system-mips -M malta -cpu 24Kf -m 256`, vendor squashfs as
initramfs, Debian `vmlinux-4.19.0-21-4kc-malta` because the board's 3.3.8 kernel needs unsupported
hardware; vendor boot chain `/etc/preinit → /sbin/init → rcS` unchanged). Guest-only aids, no vendor
binary modified: an `LD_PRELOAD` MTD shim with a volatile 1 MiB "Config" partition (loaded with the
factory defaults by the vendor `ralink_init renew`) and a **16 MiB "firmware" partition that is a RAM
file** (`/dev/mtd1`, all `0xFF`), and `/sbin/reboot` replaced by a logging stub. Exact command line:
`emulation_evidence/poc_run/qemu.txt`; driver: `poc/emu/poc_emu.py`.

```sh
qemu-system-mips -M malta -cpu 24Kf -m 256 -kernel vmlinux-4.19.0-21-4kc-malta -initrd boot.cpio.gz \
  -append 'console=ttyS0,115200 rdinit=/init rootfstype=ramfs stage=ui' -nic user,model=pcnet,restrict=on,\
net=192.168.1.0/24,host=192.168.1.254,hostfwd=tcp:127.0.0.1:44001-192.168.1.2:80 -serial stdio
python3 poc/setFwbyApm_poc.py --host 127.0.0.1 --port 44001 --size 65536
```

Observed (real outputs in `emulation_evidence/poc_run/`): 52.7 s after start the vendor goahead
serves `/login.asp` ("VigorAP912C") and the guest prints the live nvram values
`Login=admin Password=admin apmc_en=1`. All five probes of one run:

![image](image/3_emulation.png)

Serial console and guest monitor for probe 5 — the vendor `mtd` tool erases and writes the emulated
"firmware" partition, and `goahead` spawns the reboot:

![image](image/4_emulation.png)

| Static claim | Emulation result |
|---|---|
| Basic login is the only gate, defaults admin/admin | no credentials / wrong password → 401; admin/admin → handler reached (500 for a wrong chunk number, 200 for the upload) |
| Staged bytes are flashed without validation | 65,568 bytes (64 KiB text + multipart trailer) now non-`0xFF` in `/dev/mtd1`; PoC text at offset 0 |
| Flash then forced reboot | `Erasing firmware ...`, `Writing from <stdin> to firmware ...`, `65568+0 records in`, `128+1 records out`, then `/bin/sh -c sleep 3 && reboot &` and a reboot request 3 s later |

The run was repeated from the delivered scripts with the same result. A further run (`altcheck`) with
the admin password changed in the guest via `nvram_set` shows the gate is the real login:
`admin:<new>` → 500, `admin:admin`, `<new>:<new>` and `root:<new>` → 401
(`emulation_evidence/poc_run/altcheck/`). Listening sockets of the booted user space (goahead 80/443,
dropbear 22, telnetd 23, tr069_client 9069, dray_apm/dray_apm2, dray_fwup UDP 67/138):

![image](image/5_emulation.png)

Not emulated: real NOR flash, the vendor kernel, wireless hardware and a boot into the written image;
the full 12 MiB vendor image was not pushed through the endpoint (64 KiB were). The stock
`emu_boot_probe.py` reports `BootFail` for this firmware (no TCP listener on port 80 within its
43 s budget; without an MTD device the vendor init repeats "Could not open mtd device" /
"NVRAM CRC ERROR" — Codex record `emulation_evidence/boot.json`, `plain-console.log`); the MTD shim
above is what makes the vendor user space boot far enough to serve HTTP.

## Impact

An attacker with IP connectivity to the management address of the access point (factory default
192.168.1.2 on the LAN/br0 side; e.g. any device on the same office LAN or WLAN segment) and the
default — or otherwise known — administrator password can write an arbitrary image to the firmware
partition; the device reboots into it 3 s later. This gives persistent code execution with full
privileges on every reboot (credential, configuration and traffic access from the LAN and all wireless
clients), and a simple denial of service (an invalid image bricks the AP). Score: 8.8 for the factory-default state (default credentials
count as no privilege); 6.8 with a genuine admin password (`PR:H`), 9.8 if the management interface is
reachable beyond the local segment (`AV:N`). Since the password-based gate is independent of image
validation, a compromised mesh controller or any holder of the admin password can also push a
downgrade or backdoored image.

## Suggested Remediation

1. Do not ship a shared administrator password: use a per-device random password (label/QR) or force a
   password change server-side before any management function is usable; keep the APM endpoint disabled
   until an administrator enables it.
2. Verify a vendor signature (e.g. RSA-PSS/Ed25519 over the image, product id and version) inside
   `setFwbyApm` — and in the bootloader — before erasing the firmware partition; at minimum apply the
   same magic/CRC/product checks as `upload.cgi` and add anti-rollback.
3. Bind `/goform/setFwbyApm` and `/goform/ApmCfg` to an authenticated session with CSRF protection or
   to a mutually authenticated controller instead of per-request Basic credentials, and disable
   `telnetd` and other debugging services on production images.

## Verification notes

Everything below was re-checked against the zip at `downloads/batch_14/draytek/VigorAP 912C_v1.4.15.zip`
(SHA-256 as in the table; `ap912c_g1765_1415.all`, uImage header + SquashFS 4.0/xz at 0x170000,
MIPS32r2 big-endian, uClibc) with capstone and the squashfs extracted into `_work/`. Confirmed: the
handler and security-handler addresses and strings, the three form fields, the flash commands, the
factory defaults in `RT2860_default_vlan:5-6,209-210,353`, `drayRC:81-97`, and the `upload.cgi` /
`upload_bootloader.cgi` strings. Differences from the original analysis report:

* **`dray_fwup` is started by default.** The report calls it "not started" because `drayRC:93` is
  commented out, but `/sbin/lan.sh:21-22` runs `dray_fwup &` unconditionally; emulation shows it as
  PID 563 bound to UDP 67/138/56415.
* The `admin` password hash is in **`etc/passwd:1`**, not in `etc/shadow` (which only has `root:x:…`).
* `login.min.js` is **not missing**: `/etc_ro/web/vendor` → `/etc_ro/lighttpd/www/vendor/dist/js/login.min.js`
  posts `sUserName`/`sSysPass` in clear text to `/goform/wlogin`.
* The claim that `apmc_check_account_password_en` can switch off the password check is **not
  supported**: inside `goahead` that key is only written by the `ApmCfg` form (0x425714); the
  security handler has no such switch. It is dropped from this report.
* Field semantics were made precise: `fwsnum` is the chunk counter, `fwtmplen` the chunk length,
  `data` is base64 (decoder at 0x405404), and the staged file is re-parsed as a multipart body
  (`fwrite` is at 0x460a74, not 0x460a34). The Basic gate compares the user name with nvram `Login`
  and the password with nvram `Password` (confirmed by the `altcheck` run).
* The Codex emulation record was validated (BootFail with the stock probe; login page and socket list
  match this run) and extended with the PoC run above. The CVE ID, the vendor's stance on firmware
  signing and other firmware versions were not assessed.

## References

- Firmware URL: https://fw.draytek.com.tw/VigorAP%20912C/Firmware/v1.4.15/VigorAP%20912C_v1.4.15.zip
- Firmware ID: B14-10 (analysis: `analysis_batch_14/runs/B14-10/report.md`, issue 2 "APM upgrade authorisation chain", issue 1 "no signature verification")
- PoC and emulation: `poc/README.md`, `emulation_evidence/README_run.md`, `emulation_evidence/poc_run/README_run.md`
