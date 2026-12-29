# LevelOne WAC-2000 — Firmware update has no signature verification (MD5 only): attacker-modified firmware is flashed to the OS partition

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (administrator web upload via shipped `admin`/`admin`; 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` where `Dev_OP_Check_Mac() != 1` leaves `check_token` bypassed) |
| Affected firmware | `WAC-2000-V1-Build20230426144318-EN.zip` (WAC-2000 V1, Build 20230426144318, HW V1.1, SW V2.0) |
| SHA-256 | `678b8f32e49b82b3a5215e24730a1a136998723932d186559d1724a81ef1dba4` (`.ubin`: `79419d0d3967832861ad547819e46df6318e09d67582648ab471fa21072d4987`) |
| Vendor | LevelOne |
| Firmware ID | B11-25 |
| Report date | 2026-12-28 |

## Summary

The LevelOne WAC-2000 firmware-update path never authenticates the firmware image. The only
checker, `/bin/sysupgrade`, compares a plain MD5 of the payload with the 16-byte MD5 stored
in the same attacker-supplied 48-byte header, then writes the payload straight to the MTD
partition that holds the kernel with the embedded initramfs rootfs, and reboots. Anyone who
can deliver an image — a LAN attacker using the shipped web credentials `admin`/`admin`
(`etc_ro/defconfig/def_misc.conf:5-6`), a man-in-the-middle of the plain-HTTP cloud
download, or anyone with a shell on the device — can therefore install arbitrary firmware
and owns the device after the reboot. In the emulated device the web upload endpoint even
accepted the image with no session at all. Verified statically and dynamically in QEMU.

## Vulnerability Details

### Image format and the only check

The update file is `<48-byte vendor header><uImage header><LZMA kernel with embedded initramfs CPIO>`:

| Offset | Content | Checked by `sysupgrade`? |
|---|---|---|
| 0x00 | `"QQ\xff\xff"`, at 0x04 `"MT7621\0\0"` | yes, `strncmp` at `0x400eec` / `0x400f10` |
| 0x0c | payload length, big-endian (7,324,286) | only against the partition size (`0x400fa8`) |
| 0x10 | MD5 of the payload (16 bytes) | **the only integrity check** (`0x40101c`–`0x401070`) |
| 0x20 | ASCII partition digit `'3'` | must be `'0'`..`'3'` (`0x400ec4`–`0x400ed0`) |
| 0x30 | payload = uImage + LZMA kernel (rootfs is inside the kernel image) | not parsed at all |

`/bin/sysupgrade` (MIPS32 LE, stripped, 11,816 B, sha256 `38c36d51ee69…`) reads the whole
file, runs the checks above, and when `memcmp(md5(payload), header+0x10, 16) == 0` it does
`open("/dev/mtdblock3", O_RDWR|O_DSYNC)` (`0x4010f8`), `write(fd, buf+0x30, imagelen)`
(`0x401118`) and `system("/sbin/delayreboot.sh\t3 &")`. There is no RSA/ECDSA/HMAC step
and no verification key anywhere in the image (rootfs scan for `RSA_verify`, `X509`, `PEM`,
`ucert`, `signature`: none). MD5 lives in the attacker-controlled header, so recomputing it
is trivial and the check provides no authenticity.

![image](image/1.png)

### Who calls it

![image](image/2.png)

- **Web upload (AC's own firmware):** `html/desktop/views/system/upgrade.html:627` posts the
  multipart form `FirmwareUpgrade` (file field `filename`) to
  `/cgi-bin/dev_manage?opcode=4&UPGRADE_RESET=..&UPGRADE_HOUR=..&UPGRADE_MIN=..`, served by
  `html/cgi-bin/parentcgi` (symlink target of all CGIs). The handler stores the file as
  `/var/upgrade_sw.bin` and runs `/bin/sysupgrade /var/upgrade_sw.bin >/dev/null 2>&1 &`.
  Its session check is conditional: at `parentcgi` `0x40ccbc`–`0x40ccf8`, `check_token()`
  is called for `opcode=4` **only if `Dev_OP_Check_Mac() == 1`**; otherwise the request
  continues unauthenticated (`bne $v0, 1, 0x40cd30`).
- **Cloud / URL push:** `parentcgi` runs `wget -T 200 -O /var/upgrade_sw.bin %s` with a URL
  from the cloud JSON (`package_url`) or the admin-set `fwurl`; `bin/cloud-client` talks to
  `http://<sys_cloud.server>/cloudnetlot/backend/…` (`iot.yowifi.net`), compares `md5sum`
  with a value from the same channel (`"Auth MD5:OK"`) and runs `/bin/sysupgrade`.
- **Reachability of the web entry:** factory credentials `sys_user.username="admin"` /
  `sys_user.userpwd="admin"` (`def_misc.conf:5-6`). No forced password change was found.
  `etc_ro/rcS:61-63` additionally sets a fixed uid-0 password for `admin` on every boot.
- No anti-rollback: nothing compares build numbers (`READ_ME.txt` only warns humans).

## Proof of Concept

```sh
# 1) attacker image: change payload bytes, then recompute the only thing the device verifies
python3 poc/make_poc_image.py WAC-2000-V1-Build20230426144318-EN.ubin poc_accepted.bin
#    header MD5   : 38c70af1b2556afed1e85b30181aedcb   (= md5 of the modified payload)
#    control      : poc/make_poc_image.py ... poc_badmd5.bin --keep-md5   (stale 9a9648c7…)
# 2) upload (device-side effect: /var/upgrade_sw.bin -> /bin/sysupgrade -> reboot after 3 s)
curl -s -X POST http://<device>/cgi-bin/login -d 'opcode=1&username=admin&password=admin'
curl -s -b 'stork=<token>' -F 'filename=@poc_accepted.bin' \
     'http://<device>/cgi-bin/dev_manage?opcode=4&UPGRADE_RESET=0&UPGRADE_HOUR=0&UPGRADE_MIN=0'
# {"result":"0","lanip":""}
# 3) full reproduction in QEMU (unpack, build images, Level-2 run, full-system boot + HTTP PoC)
bash poc/emu/run_emulation.sh WAC-2000-V1-Build20230426144318-EN.zip /tmp/b11-25-out
```

The PoC image differs from the official one only in the uImage "Image Name" field
(`PoC-BACKDOOR-MARKER-B11-25`); the uImage header CRC is recomputed so it stays well-formed.
A real attacker backdoors the rootfs the same way: the initramfs is an unencrypted newc CPIO
inside the LZMA stream, and nothing on the device inspects it. See `poc/README.md`.

## Emulation Verification

**Level 1 — full-system QEMU (mipsel).** The vendor kernel (MT7621, 3.10.14+) cannot run on
QEMU's Malta machine, so the unmodified vendor CPIO is booted with the Debian
`vmlinux-4.19.0-21-4kc-malta` kernel: vendor BusyBox init → `/etc_ro/rcS` → lighttpd 1.4.50
on `192.168.188.1:80`. Four RAM-only stand-ins were installed after the vendor boot
(`poc/README.md`): `/dev/mtdblock3` is a regular file (Malta has no flash), the reboot
script logs instead of rebooting, a logging wrapper keeps the vendor `sysupgrade` byte-identical
as `/bin/sysupgrade.real`, and the factory-MAC partition is a synthetic file. Command in
`poc/emu/out/level1/qemu.cmd`, captured output in `poc/emu/out/`.

| Step | Request to the emulated device | CGI response | `sysupgrade` run | `/dev/mtdblock3` written | reboot scheduled |
|---|---|---|---|---|---|
| A | crafted image, **no login, no Cookie** (first request after `GET /`) | `{"result":"0"}` | yes | **yes** | yes |
| B | crafted image, wrong cookie `stork=0000000000000000` | `{"result":"0"}` | yes | **yes** | yes |
| C | crafted image with the `admin`/`admin` session token | `{"result":"0"}` | yes | **yes** | yes |
| D | same modification, **official MD5 left in header** | `{"result":"0"}` | yes | no | no |

![image](image/3_emulation.png)

For every accepted upload the vendor binary printed `Dev /dev/mtdblock3 write OK!` and
`Upgrade Firmware Success!`, 7,324,286 bytes were written, the MD5 of the "flash" equals the
MD5 the PoC put in the header, and the attacker marker is inside the partition. Step D shows
that the MD5 comparison is really the only gate: with a stale header MD5 `sysupgrade` prints
`Image checksum mismatched!` and writes nothing.

![image](image/4_emulation.png)

**Level 2 — qemu-user.** The same vendor `/bin/sysupgrade` run with `qemu-mipsel -L rootfs`
on the three images gives the same verdicts outside the VM.

![image](image/5_emulation.png)

**Comparison with the static analysis**

| Static claim | Dynamic result |
|---|---|
| MD5 from the header is the only integrity check (`0x40101c`–`0x401070`) | confirmed: recomputed MD5 → write; stale MD5 → `Image checksum mismatched!` |
| MD5 range == written range (`buf+0x30`, `imagelen`) | confirmed: flash md5 = `38c70af1…` = md5(modified payload), 7,324,286 bytes |
| Successful write is followed by `/sbin/delayreboot.sh 3` | confirmed (0.2–0.4 s after `sysupgrade` starts) |
| `admin`/`admin` are accepted by `/cgi-bin/login` | confirmed: `{"result": "1", …}` |
| Upload entry is guarded by `check_token` | only when `Dev_OP_Check_Mac() == 1` (`0x40ccdc`); steps A and B needed no valid session |
| Cloud path (`wget http://…`, `Auth MD5:OK`) | not exercised |

**Not verified / limits.** No hardware was used; the flash target is a regular file; the
vendor kernel was not booted and a bootable backdoored image was not built; the cloud path
was not run. The token gate and the `admin` login behave differently from a healthy device
because the synthetic MAC partition fails the vendor MAC check (see next section).

## Verification notes (re-checked against the real firmware; differences from the original report)

- All cited offsets in `/bin/sysupgrade`, the strings in `parentcgi` / `cloud-client`, the
  `def_misc.conf` lines and the header/MD5 values were re-derived from the firmware and match.
- **Web entry corrected:** the AC's own firmware is uploaded to `/cgi-bin/dev_manage?opcode=4`
  (`upgrade.html:627`); `ac_manage_devupgradefile` is what the managed-AP upgrade page uses
  (`views/ac/dev_upgrade.html`). Confirmed dynamically: `dev_manage?opcode=4` flashes the AC.
- **Token gate corrected (polarity reversed in the original report).** The original report
  says `Dev_OP_Check_Mac()==1` skips `check_token` (marked UNKNOWN). In the binary it is the
  opposite: for `opcode=4` the token is checked only when `Dev_OP_Check_Mac() == 1`
  (`0x40ccdc: bne $v0, 1, 0x40cd30` jumps past `check_token` at `0x40cce4`). The emulation
  matches: its synthetic MAC partition fails the vendor MAC check, `login` answers
  `check_mac: "0"` and withholds the token (it is written to `/var/usertoken`), and the
  upload needed no session (steps A, B). On a production unit with a valid factory MAC the
  token is presumably enforced; that path is the default `admin`/`admin` login (steps
  login + C). Not shown on hardware.
- **Hard-coded uid-0 password is not limited to the factory-MAC state:** `etc_ro/rcS:61-63`
  runs unconditionally at every boot (`admin` with `476t*_f0%g09y`); only `telnetd` (line 46,
  inside the `rcS:37-49` block) is conditional. `etc_ro/proftpd.conf` uses
  `AuthUserFile /etc/passwd`, `RootLogin on`, `UserAlias anonymous admin` (not tested).
- `def_misc.conf:42-44` also ships cloud `appid`, `appsecret` and `productid`.
- `sysupgrade` deletes the image it was given (`rm -f %s`) and exits 0 in every case, so its
  exit status cannot be used as an indicator; it never looks at the uImage header (CRC unused).
- Unauthenticated acceptance (steps A/B) is an emulation result obtained in the device-MAC
  error state; treat PR:N as unconfirmed until reproduced on a real unit.
- The earlier tool probe (`emulation_evidence/boot.json`) reported `BootFail` because the
  vendor lighttpd config names a build-machine module path; the manual Malta boot reached
  HTTP 200 with pages byte-identical to the firmware files (`emulation_evidence/`).

## Impact

Persistent full control of the WAC-2000 (and, through its management role, of the APs it
manages): the attacker-chosen kernel and rootfs run as root after the automatic reboot, with
no integrity check at any later update or boot step covered by this image. The checksum check
can be satisfied by anyone, so it stops only accidental corruption, not tampering. The same
weakness allows silent downgrades to vulnerable builds.

## Suggested Remediation

1. Sign the firmware image (e.g. RSA-3072/ECDSA P-256 over a SHA-256 of the payload) and
   verify the signature in `/bin/sysupgrade` against a public key stored outside the
   upgrade partition, before any flash write; remove the plain-HTTP download or require the
   signature for that path too.
2. Require an authenticated, non-default admin session for the upload endpoint on every
   device state, and remove the hard-coded credentials (`def_misc.conf`, `rcS:61-63`).
3. Enforce a vendor build counter to prevent downgrades.

## References

- Firmware URL: https://download.level1.info/Project/Firmware/WAC-2000-V1-Build20230426144318-EN.zip
- Firmware ID: B11-25
- Static analysis: `analysis_batch_11/runs/B11-25/report.md`, `verdict.json`
- Reproduction and captured output: `poc/` (`poc/README.md`, `poc/emu/out/`)
