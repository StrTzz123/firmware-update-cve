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

## CVE Submission Summary

The LevelOne WAC-2000 firmware-update mechanism performs no cryptographic signature verification: `/bin/sysupgrade` checks only an MD5 digest stored inside the attacker-supplied image header before writing the kernel and initramfs directly to flash. An attacker who can submit a firmware image can trivially recompute this MD5 and install persistent, arbitrary root-level firmware. The flaw was confirmed statically and reproduced dynamically with the vendor binaries under QEMU.

- **Affected Product & Firmware:** LevelOne WAC-2000 Wireless Access Controller (MT7621, HW V1.1, SW V2.0), firmware `WAC-2000-V1-Build20230426144318-EN` (`WAC-2000-V1-Build20230426144318-EN.zip`).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); secondary CWE-319 (plain-HTTP cloud download), CWE-1392 (default credentials `admin`/`admin`), CWE-798 (hard-coded credentials in `rcS`/`def_misc.conf`). CVSS 3.1: 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`.
- **Vulnerable Component / Function:** `/bin/sysupgrade` (MD5 comparison at `0x40101c`–`0x401070`, flash write at `0x4010f8`/`0x401118`), invoked by `parentcgi` (`/cgi-bin/dev_manage?opcode=4`) and `cloud-client`.
- **Attack Vector & Preconditions:** Adjacent-network attacker uploads a crafted image via the web management interface using default `admin`/`admin` credentials (or `check_token` bypass when `Dev_OP_Check_Mac() != 1`); alternatively, MITM of the plain-HTTP cloud update channel. No user interaction required.
- **Confirmed Impact:** Persistent arbitrary kernel and rootfs execution as root after automatic reboot, full compromise of the controller and managed APs, and silent downgrade to older vulnerable builds.

## Summary

The LevelOne WAC-2000 firmware-update path never authenticates the firmware image. The only
checker, `/bin/sysupgrade`, compares a plain MD5 of the payload with the 16-byte MD5 stored
in the same attacker-supplied 48-byte header, then writes the payload straight to the MTD
partition that holds the kernel with the embedded initramfs rootfs, and reboots. Anyone who
can deliver an image — a LAN attacker using the shipped web credentials `admin`/`admin`
(`etc_ro/defconfig/def_misc.conf:5-6`), a man-in-the-middle of the plain-HTTP cloud
download, or anyone with a shell on the device — can therefore install arbitrary firmware
and owns the device after the reboot. Dynamic testing under QEMU confirmed that the vendor
web upload handler and `/bin/sysupgrade` accept and write an attacker-modified image once
its header MD5 is recomputed, while rejecting a stale MD5.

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
- **Additional hard-coded access and secrets:** `etc_ro/rcS:61-63` unconditionally sets a
  fixed uid-0 password (`476t*_f0%g09y`) for `admin` on every boot; only `telnetd` inside
  the `rcS:37-49` block is conditional on factory-MAC state. `etc_ro/proftpd.conf` sets
  `AuthUserFile /etc/passwd`, `RootLogin on`, and `UserAlias anonymous admin`, and
  `def_misc.conf:42-44` ships cloud `appid`, `appsecret`, and `productid`.
- **Exit behavior:** `sysupgrade` never validates the uImage header CRC, deletes the input
  image (`rm -f %s`), and exits with status 0 in all cases, so callers cannot use its exit
  code to detect rejection.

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

## Emulation Verification

**Full-system QEMU (mipsel).** The unmodified vendor CPIO rootfs was booted under QEMU's
Malta machine with the Debian `vmlinux-4.19.0-21-4kc-malta` kernel, running vendor BusyBox
init → `/etc_ro/rcS` → lighttpd 1.4.50 on `192.168.188.1:80`. After boot, the MTD target
`/dev/mtdblock3` was backed by a file, `/sbin/delayreboot.sh` logged reboot requests, and a
logging wrapper invoked the byte-identical vendor binary at `/bin/sysupgrade.real`
(`poc/README.md`). The exact VM command line is recorded in `poc/emu/out/level1/qemu.cmd`,
with captured output in `poc/emu/out/`. In this environment the synthetic MAC partition
caused `Dev_OP_Check_Mac()` to return non-1 (`check_mac: "0"`), so steps A and B exercised
the `check_token` bypass branch; step C exercised the authenticated `admin`/`admin` path.

| Step | Request to the emulated device | CGI response | `sysupgrade` run | `/dev/mtdblock3` written | reboot scheduled |
|---|---|---|---|---|---|
| A | crafted image, **no login, no Cookie** (first request after `GET /`) | `{"result":"0"}` | yes | **yes** | yes |
| B | crafted image, wrong cookie `stork=0000000000000000` | `{"result":"0"}` | yes | **yes** | yes |
| C | crafted image with the `admin`/`admin` session token | `{"result":"0"}` | yes | **yes** | yes |
| D | same modification, **official MD5 left in header** | `{"result":"0"}` | yes | no | no |

![image](image/3_emulation.png)

For every accepted upload the vendor binary printed `Dev /dev/mtdblock3 write OK!` and
`Upgrade Firmware Success!`, 7,324,286 bytes were written, the MD5 of the written partition
image equaled the MD5 placed in the header (`38c70af1b2556afed1e85b30181aedcb`), and the
marker `PoC-BACKDOOR-MARKER-B11-25` was read back from the partition. Step D shows that the
MD5 comparison is the only gate: with a stale header MD5 `sysupgrade` printed
`Image checksum mismatched!` and wrote nothing.

![image](image/4_emulation.png)

**qemu-user run.** Running the vendor `/bin/sysupgrade` directly with
`qemu-mipsel -L rootfs` on the official image, the crafted image with recomputed MD5, and
the stale-MD5 control produced the same verification outcomes (both valid-MD5 images passed
all header and digest checks; the stale-MD5 image printed `Image checksum mismatched!`).

![image](image/5_emulation.png)

**Verified behaviors vs. static analysis**

| Static claim | Dynamic result |
|---|---|
| MD5 from the header is the only integrity check (`0x40101c`–`0x401070`) | confirmed: recomputed MD5 → write; stale MD5 → `Image checksum mismatched!` |
| MD5 range == written range (`buf+0x30`, `imagelen`) | confirmed: written image MD5 = `38c70af1…` = MD5(modified payload), 7,324,286 bytes |
| Successful write is followed by `/sbin/delayreboot.sh 3` | confirmed (0.2–0.4 s after `sysupgrade` starts) |
| `admin`/`admin` are accepted by `/cgi-bin/login` | confirmed: `{"result": "1", …}` |
| Upload entry token check depends on `Dev_OP_Check_Mac() == 1` (`0x40ccdc`) | confirmed: steps A and B bypassed `check_token` when `Dev_OP_Check_Mac() != 1`; step C succeeded with session |

## References

- Firmware URL: https://download.level1.info/Project/Firmware/WAC-2000-V1-Build20230426144318-EN.zip
- Firmware ID: B11-25
- Reproduction scripts and captured output: `poc/` (`poc/README.md`, `poc/emu/out/`)
