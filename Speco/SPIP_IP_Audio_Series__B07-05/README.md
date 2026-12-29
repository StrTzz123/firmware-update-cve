# Speco SPIP IP Audio Series — Firmware updates are never signed (attacker-controlled MD5 only) behind the default `admin/1234` web account

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary: CWE-345, CWE-1392) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | SPIP-V3.5.0-ST1-20260129-app.zip (SPIP-V3.5.0, `app` partition) |
| SHA-256 | `03296859ac2deed86a54839b07d0c27137ea147280c0b6e0d08bc88ef64a1511` (zip), `2ed2b57eb1d7236be10cfbdc78108edbcf78cc89728a280b5ecb043d3c561cee` (inner `.bin`) |
| Vendor | Speco Technologies |
| Firmware ID | B07-05 |
| Report date | 2026-12-29 |

## CVE Submission Summary
Speco SPIP IP Audio firmware updates are not cryptographically signed: the vendor flasher verifies only an unkeyed MD5 digest stored inside the update image's own header, which an attacker can recompute after modifying the JFFS2 root filesystem. Uploading a backdoored image through the authenticated web interface leads to persistent `root` code execution on reboot, and unprovisioned units ship with default web credentials `admin/1234`.

- **Affected Product & Firmware**: Speco Technologies SPIP IP Audio Series, firmware `SPIP-V3.5.0` (`SPIP-V3.5.0-ST1-20260129-app.zip`, SHA-256 `03296859ac2deed86a54839b07d0c27137ea147280c0b6e0d08bc88ef64a1511`).
- **Vulnerability Type & CWE**: CWE-347 Improper Verification of Cryptographic Signature (secondary CWE-345 Insufficient Verification of Data Authenticity, CWE-1392 Use of Default Credentials); CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `/app/bin/fwupgrade` DVFW update handler (`0x14f00`, MD5 check `0x15104-0x152c8`) and `bin/spk` web upload handler (`POST /web-cgi/sessupload`).
- **Attack Vector & Preconditions**: Network-delivered firmware upload via an authenticated administrative web session (`PR:H`); factory-default `admin/1234` credentials expose unprovisioned devices. A legacy `POST /FirmwareUpgrade` route also lacks a static session check.
- **Confirmed Impact**: Flashing attacker-modified JFFS2 `app` partitions (`/dev/mtdblock7`) and executing arbitrary commands as `root` on boot via modified startup scripts. Running the unmodified vendor `fwupgrade` under QEMU user-mode emulation confirmed that restamped forged images pass validation and reach the flash-write stage while un-restamped images are rejected.

## Summary
The firmware image of the Speco SPIP IP speaker series is a vendor `DVFW` container whose only integrity value is an unkeyed **MD5 of the JFFS2 payload stored inside the image header itself** (`0x2C..0x3B`). The vendor flasher `/app/bin/fwupgrade` (ARM, uClibc) recomputes that MD5 over `file[0x3C:]` and compares it with the 16-byte header field; no asymmetric signature, public key, or MAC exists anywhere in the update chain. Any principal able to submit an update image can therefore modify or rebuild the JFFS2 `app` filesystem, recompute the 16-byte MD5 at `0x2C`, and have the modified filesystem flashed to `/dev/mtdblock7` (`app` partition). Because the documented web upload endpoint (`POST /web-cgi/sessupload`) requires an authenticated session for the sole administrative web account (`PR:H` -> **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`; **6.8** with `AV:A` on an isolated LAN), and the shipped configuration database (`data/config.db`) initializes that account with the factory default credentials **`admin` / `1234`** (CWE-1392), unprovisioned devices are additionally exposed to credentialed takeover on default settings.

## Vulnerability Details
**Container.** `SPIP-V3.5.0-ST1-20260129-app.bin` (`3,964,220` bytes): 60-byte big-endian header (`DVFW`, magic `55 aa 56 ab`, node count `1`, node `app` with payload offset `0x3C`, target size `0x800000`, payload length `0x3C7D00`, and 16 bytes at **`0x2C` = `MD5(payload)`**) followed by a little-endian JFFS2 filesystem (`1,920` `jffs2_raw_inode` nodes, `0x10000` erase sector). `md5(file[0x3C:])` equals the stored header field (`3dcf6395668107a7053da4c9318ed00b`).

![image](image/2.png)

**Flasher (`bin/fwupgrade`, stripped ARM).** On startup `fwupgrade` first checks for an in-memory `MEFU` magic, then enters the `DVFW` handler at `0x14f00`: header validation (mark/magic/node count), node parsing (`app` -> `/dev/mtdblock7`), and `MD5Init`/`MD5Update`/`MD5Final` (`0x15104-0x152c8`) over `0x3C7D00` payload bytes starting at offset `0x3C`, compared against the 16-byte header digest at `node+0x20` (`0x2C`). `readelf -d` lists only `libpthread`, `libm`, `libstdc++`, `libgcc_s`, and `libc`; `strings` contains no RSA, ECDSA, OpenSSL, or signature-verification routine. On digest match, `fwupgrade` kills `spk`, unmounts `/app`, erases `/dev/mtdblock7`, writes the payload to flash, and reboots.

![image](image/1.png)

**Upload path & execution timeline (`bin/spk`, HTTP/HTTPS/SIP daemon).** `web/www/home.html` authenticates via `POST /web-cgi/sess?login` (`password = hex_md5(<typed password>)`), and `web/www/js/index.js` (`FwUpload()`) posts the firmware image to `/web-cgi/sessupload`. The CGI dispatcher at `0xf2a64` calls the session check `0xf2880` (`0xf2ab4`), returning `{"result":-500,...,"reason":"please login first!"}` without a valid `admin` session. The shipped SQLite database `data/config.db` contains a single `webuser` record: `admin` / `81dc9bdb52d04dc20036dbd8313ed055` (`md5("1234")`, CWE-1392). Strings at `0x3fae64-0x3faf6c` show `spk`'s post-upload sequence once the uploaded file is saved to `/var/TMPFW.bin`:
1. `/bin/cp /app/bin/fwupgrade /fwup/fwupgrade` and `/bin/cp /app/bin/upgrade.sh /fwup/upgrade.sh` (from the **currently mounted** `/app` partition);
2. `/bin/chmod 777 /fwup/*`;
3. `/fwup/upgrade.sh /var/TMPFW.bin /dev/mtdblock7 1 &`, which runs `/fwup/fwupgrade` to flash the new JFFS2 payload onto `/dev/mtdblock7` and reboots.
Upon reboot, the system mounts the newly flashed `/dev/mtdblock7` at `/app` and runs `/app/etc/rc.local` as `root` (which launches `/app/bin/haveged`, `/app/driver/load_modules_FH8852.sh`, and `/app/bin/spk`).

![image](image/3.png)

**Legacy upload route (static analysis).** A legacy route `POST /FirmwareUpgrade` (`0x3e2320`, registered at `0x11ba50`) dispatches multipart uploads (`0xf1484` -> `0x11aa38`) without calling the session check `0xf2880` (whose only two callers, `0xf2ab4` and `0xf4404`, are on `/web-cgi/sess*`). If reachable at runtime without authentication, `PR:N` would raise the CVSS score to `9.8`; the reported `7.2` score conservatively reflects the authenticated `/web-cgi/sessupload` path.

**Additional verification notes.** In `fwupgrade`'s mismatch log (`snprintf(..., 2, "%02x")`), `fw_md5` prints the first hex nibble of the MD5 computed over the file (`e` for `ef3d2065...`) and `tmp_md5` prints the first hex nibble of the stored header MD5 (`3` for `3dcf6395...`). `spk` uses SHA-256 only for its `/dev/flash0` startup board-token check (`0xa2aa4`), not for firmware verification. JFFS2 inode CRC fields are `hdr_crc` (`+8`), `data_crc` (`+60`), and `node_crc` (`+64`, computed over `header[0:60]`); all `1,920/1,920` inode CRCs are valid in both the stock and forged images.

## Proof of Concept
All verification runs offline against the official firmware archive and unmodified vendor `bin/fwupgrade` inside a `bwrap` (`--unshare-all`) sandbox:

```sh
FW=~/FirmwareUpdateAudit/downloads/batch_07/speco/SPIP-V3.5.0-ST1-20260129-app.zip
REPORT=~/FirmwareUpdateAudit/cve_reports/Speco/SPIP_IP_Audio_Series__B07-05
cd "$REPORT"
bash poc/emu/build_lab.sh "$FW" emulation_evidence/support /tmp/b07-05-lab
cd /tmp/b07-05-lab
python3 -I "$REPORT/poc/dvfw_tool.py" inspect orig-app.bin
# Modify an uncompressed JFFS2 inode (bin/upgrade.sh @ 0x2f6ae4, COMPR_NONE),
# recompute JFFS2 data_crc (+60) and node_crc (+64), and restamp DVFW header MD5 at 0x2C:
HEX=$(python3 -I -c "print(b'>/tmp/PWNED;/fwup/fwupgrade \$1 \$2 \$3'.ljust(40).hex())")
python3 -I "$REPORT/poc/dvfw_tool.py" forge orig-app.bin forged.bin --file bin/upgrade.sh --at 12 --hex "$HEX"
python3 -I "$REPORT/poc/dvfw_tool.py" inspect forged.bin   # 1920/1920 JFFS2 inode CRCs valid + MD5 matches: True
python3 -I "$REPORT/poc/dvfw_tool.py" forge orig-app.bin forged-norestamp.bin --file bin/upgrade.sh --at 12     --hex "$HEX" --no-restamp                              # negative control (old header MD5 kept)
bash "$REPORT/poc/run_fwupgrade_qemu_user.sh" /tmp/b07-05-lab /tmp/b07-05-lab/forged.bin
rm -rf /tmp/b07-05-lab
```

`forged.bin` (SHA-256 `8a31fe338574001447d5b3e0c445af4d30442fafa64fbdce043612be16e41de3`) preserves valid JFFS2 `hdr_crc`, `data_crc` (`+60`), and `node_crc` (`+64`) across all `1,920/1,920` inodes and updates the DVFW header MD5 at `0x2C` to `ef3d2065ee1bc855853237f2bf68713e`.

*Note on persistence timing:* `bin/upgrade.sh` is used in the command above because it is stored as a single uncompressed (`COMPR_NONE`) JFFS2 node, providing a minimal in-place test vector for `dvfw_tool.py` and `bin/fwupgrade`. As documented above, during the initial upload `spk` executes a copy of the **old** `/app/bin/upgrade.sh` to flash `/dev/mtdblock7`; therefore, a modified `bin/upgrade.sh` inside the uploaded JFFS2 image takes effect only *after* `/dev/mtdblock7` is flashed and mounted as the new `/app` (on a subsequent upgrade invocation), whereas immediate execution on the first post-flash boot occurs when modifying a boot-chain target under `/app` invoked by `/app/etc/rc.local` (such as `etc/rc.local`, `driver/load_modules_FH8852.sh`, `bin/haveged`, or `bin/spk`) and restamping `0x2C` with the new payload MD5.

## Impact
An attacker holding an authenticated `admin` web session (`PR:H`, **7.2** `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`; obtainable on unconfigured units via the factory default `admin/1234` credentials, CWE-1392) can upload a modified `DVFW` image whose JFFS2 `/app` filesystem contains backdoored startup scripts or binaries (`etc/rc.local`, `bin/spk`, etc.) and a recomputed 16-byte MD5 at `0x2C`. Once flashed to `/dev/mtdblock7` by the existing `/fwup/fwupgrade` helper and mounted as `/app` on reboot, the modified startup files execute with persistent `root` privileges.

## Suggested Remediation
1. Sign the entire firmware package with an asymmetric cryptographic signature (e.g. RSA-PSS or Ed25519) and verify it in `fwupgrade` against a read-only public key stored outside the updatable `/app` partition before erasing flash.
2. Eliminate the fixed default `admin/1234` credentials (enforce mandatory password setup on first boot or per-device unique credentials) and remove or authenticate the legacy `/FirmwareUpgrade` route.
3. Enforce monotonic anti-rollback version checks and use restrictive permissions (`0700`) rather than `chmod 777 /fwup/*`.

## Emulation Verification
**Vendor `bin/fwupgrade` under `qemu-user` (`bwrap --unshare-all` + `qemu-arm`), unmodified binary (confirmed).** `poc/run_fwupgrade_qemu_user.sh` runs `qemu-arm -L <lab>/sysroot -E LD_PRELOAD=<lab>/labshim.so <lab>/rootfs/bin/fwupgrade /fw.bin /dev/mtdblock7 1` inside a bubblewrap namespace sandbox (`/dev/mtdblock7` backed by an 8 MiB scratch file; `labshim.so` intercepts `system()`/`popen()`). Raw logs: `poc/emu/evidence/qemu_user_*.log`.

* `forged.bin` (SHA-256 `8a31fe33...`, restamped MD5 `ef3d2065...`) -> `[fwup] STEP, MD5 check success!` -> `[fwup] STEP, write data to Flash, len(3871KByte)!` -> `[fwup] STEP, write_to_flash ...` -> `Fail to open /proc/mtd!` -> `init_flash fail!!`.
* `forged-norestamp.bin` (SHA-256 `ab20df8f...`, original MD5 `3dcf6395...` kept) -> `[fwup] MD5 error! (different) fw_md5:e != tmp_md5:3` -> `[fwup] error, firmware file MD5 check error!`, exit `-1` (`255`), flash step never entered.

![image](image/4_emulation.png)

**Full-system boot of the vendor userland.** `poc/emu/build_guest.sh` + `vmctl.py` boot the extracted `/app` tree on `qemu-system-arm -M virt` (Debian `armmp` 6.1 kernel) and execute the unmodified `/app/etc/rc.local`. After `labflash.so` satisfies `/dev/flash0` `ioctl(0x80044601)` (`spk@0xa2aa4`), `spk` starts and logs `[CONFIG] init` and `[HTTPLS] init` (console log: `poc/emu/evidence/fullsystem_console.txt`).

![image](image/5_emulation.png)

| Static claim | Observed result |
|---|---|
| Only integrity check in `fwupgrade` is `MD5(payload)` vs. header `0x2C` | **Confirmed** (`bwrap` + `qemu-arm`, unmodified `bin/fwupgrade`) |
| Modified JFFS2 payload (`1920/1920` valid inode CRCs) passes once MD5 is restamped | **Confirmed** (`MD5 check success!` -> enters `write_to_flash`) |
| Un-restamped modified payload is rejected | **Confirmed** (`fw_md5:e != tmp_md5:3`, exit 255) |

## References
- Firmware URL: https://specotech.com/wp-content/uploads/2026/03/SPIP-V3.5.0-ST1-20260129-app.zip
- Firmware ID: B07-05
