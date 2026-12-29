# LevelOne WAB-8011 — No firmware signature verification: unsigned image accepted by the web upload and handed to `mtd write - firmware`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); prerequisite CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 8.0 `CVSS:3.1/AV:A/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `WAB-8011-V1-S-Build20191219100710.zip` (`etc/lsb-version`: LevelOne-WAB-8011-V1-S-Build20191219100710, QSDK QCA9558.LN, Linux 3.3.8, MIPS32 BE) |
| SHA-256 | `51d7f81e4566ecfd1a0cf8bf1911791f2bdf5963cfbafa977f99237036f02fba` |
| Vendor | LevelOne |
| Firmware ID | B13-19 |
| Report date | 2026-12-28 |

## CVE Submission Summary
LevelOne WAB-8011 firmware contains no cryptographic signature verification on any firmware update path, allowing a crafted unsigned image to pass the magic-byte check and be written directly to the `firmware` partition. Combined with factory-default hard-coded credentials (`admin`/`admin`) and a root web server, an adjacent attacker can achieve persistent root compromise. The full upload-to-flash command chain was reproduced in QEMU emulation.

- **Affected Product & Firmware**: LevelOne WAB-8011 (`WAB-8011-V1-S-Build20191219100710.zip`, SHA-256 `51d7f81e4566ecfd1a0cf8bf1911791f2bdf5963cfbafa977f99237036f02fba`)
- **Vulnerability Type & CWE**: CWE-494 (Download of Code Without Integrity Check); prerequisite CWE-798 (Use of Hard-coded Credentials)
- **Vulnerable Component / Function**: `parentcgi` upload handler (`0x410c28`) → `/var/upgrade-app` (`usr/sbin/sysupgrade.sh`) → `/sbin/sysupgrade` → `platform_check_image_ap135` (`lib/upgrade/ap135.sh:73-121`) → `mtd write - firmware`; also `bin/WTP` (`upgradecw.sh`) and `cloud-client`
- **Attack Vector & Preconditions**: Adjacent network (AV:A) HTTP multipart upload to `/cgi-bin/devmanage?opcode=4` with low-privilege/default `admin/admin` web session (PR:L), no user interaction; CVSS 3.1: 8.0 (`CVSS:3.1/AV:A/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`)
- **Confirmed Impact**: Acceptance and storage of an unsigned arbitrary image and execution of the unmodified upgrade chain through `mtd write - firmware` and reboot, yielding persistent root code execution on hardware (C:H/I:H/A:H).

## Summary
Every firmware update path of the LevelOne WAB-8011 V1 access point (web upload, CAPWAP/AC image push,
cloud client) ends in the same unauthenticated-in-the-cryptographic-sense flash routine: the uploaded file
is passed to `/var/upgrade-app` (= `usr/sbin/sysupgrade.sh`) → `/sbin/sysupgrade` → `mtd write - firmware`.
Nowhere is a signature, a vendor header or a version verified — the only gate is a scan for three magic
values at 64 KiB boundaries, and the CAPWAP path literally prints `*** verify image success! ***` without
checking anything. The web UI ships with the hard-coded credentials `admin` / `admin` and `mini_httpd` runs
the CGIs as root, so an attacker on the LAN segment of a device that still has its factory password can
upload an arbitrary image which is then written to the `firmware` partition and executed as root after the
reboot (persistent device takeover). The web path was reproduced in full-system QEMU emulation (mipseb).

## Vulnerability Details
The package is a ZIP holding a 16,262,731-byte `.ubin` (SquashFS 4.0/xz rootfs at 0x0, JFFS2 end marker
`deadc0de` at 0xC60000, uImage "MIPS OpenWrt Linux-3.3.8" at 0xE30000). Findings, all re-read from the extracted rootfs:

1. **Web entry** — `www/dev_manage_upgrade.html:208` posts a `multipart/form-data` form (file field `filename`) to
   `/cgi-bin/devmanage?opcode=4` (`&UPGRADE_RESET=<0|1>` appended at line 77). `www/cgi-bin/devmanage` is a
   symlink to `parentcgi` (ELF32 MSB MIPS32r2, sha256 `efd1da47…cc1e`). In `parentcgi` the POST dispatcher at
   `0x411954`–`0x411998` takes `atoi(get_content_from_querystring("UPGRADE_RESET"))` and calls the upload handler
   at `0x410c28` (single call site `jal` at `0x411994`). The handler calls
   `save_queue_for_upload("/var/upgrade_sw.bin")`, answers `{"result":0,"lanip":…}` and runs
   `do_system("/var/upgrade-app /tmp/upgrade_sw.bin %d >/dev/null 2>&1 &")` (PLT targets resolved from `.rel.plt`: `0x402ea0` = `save_queue_for_upload`, `0x402f80` = `do_system`) — no validation of the content.
   `usr/sbin/dev-init.sh:60` creates `/var/upgrade-app` as a copy of `usr/sbin/sysupgrade.sh` (`/var` → `/tmp`).
   ![image](image/3.png)
2. **Executor** — `usr/sbin/sysupgrade.sh:29` runs `/sbin/sysupgrade [-n] <image>`; `sbin/sysupgrade:157-167`
   calls `platform_check_image` and offers `-F/--force` to skip even that ("Image check … failed but --force given").
3. **The only check** — `lib/upgrade/platform.sh:73` dispatches board `ap152` to `platform_check_image_ap135`
   (`lib/upgrade/ap135.sh:73-121`): `platform_get_offset` (lines 37-70) looks for `68737173`/`73717368` (SquashFS),
   `deadc0de`/`19852003` (JFFS2 marker) and `2705` (uImage) at 64 KiB steps; the size test at lines 84-87 only
   echoes "upgrade image is too big" and does **not** `return 1`. No hash, key or certificate is involved:
   the rootfs has no `.pem` file, no `etc/opkg/keys`, no `ucert`/`openssl`/`gpg` in the update chain.
   ![image](image/2.png)
4. **Flash write** — `platform_do_upgrade_ap135` (`ap135.sh:123-163`) ends in `default_do_upgrade`
   (`lib/upgrade/common.sh:196-203`), i.e. `get_image "$1" | mtd write - firmware` (`PART_NAME=firmware`, line 8), followed by `reboot -f`.
5. **CAPWAP/AC and cloud paths** — `bin/WTP` (strings `/tmp/upgradeImage.img`, `md5sum %s >/tmp/md5temp`,
   `Compare hash value success,image data valid!`, `/usr/sbin/upgradecw.sh %s %s %d &`) downloads by TFTP through
   `usr/sbin/upgradecw.sh`, whose "verification" is a bare `echo`; `usr/sbin/cloud-client` fetches
   `wget -T 40 -t 10 -O /tmp/upsw.bin <url>` over plain HTTP and only compares the `filemd5` delivered in the same
   channel (`(sleep %s; /var/upgrade-app %s) &`). `etc/capwap/config.wtp` references `root.pem`/`client.pem` that do not exist.
   ![image](image/1.png)
6. **Prerequisite** — `etc/config/systemconf/config/account.conf:2-6` hard-codes `USER_NAME="admin"`,
   `USER_PASSWORD="admin"`, `ROOT_NAME="root"`, `ROOT_PASSWORD="root"`; `etc/mini_httpd.conf:5` is `user=root`.

## Proof of Concept
1. Build an unsigned "image" — three magic values and a marker string, everything else zero (`poc/make_poc_image.py`):
   `hsqs` at 0x0, `de ad c0 de` at 0xC60000, `27 05 19 56` at 0xE30000 → 14,942,208 bytes, md5 `87471c23577be709f1b6d86b9a9ed183`.
2. Log in with the factory-default credentials (`www/login.html:138` sends `opcode=1&username=admin&password=<pw>` to `/cgi-bin/login`).
3. Upload the file as multipart field `filename` to `/cgi-bin/devmanage?opcode=4&UPGRADE_RESET=0` with the session cookie `stork=<token>`.

```sh
python3 poc/make_poc_image.py img_B.bin            # md5 87471c23577be709f1b6d86b9a9ed183
python3 poc/poc_web_upload.py --host <device-ip> --port 80 --image img_B.bin
#  -> {"result":"1","token":"…"}  (login admin/admin)
#  -> {"result":"0","lanip":"192.168.188.253"}  (accepted; /var/upgrade-app flashes "firmware" and the device reboots)
```
`poc/poc_web_upload.py` is the exact script executed against the emulated device (see `## Emulation Verification`).
On a physical WAB-8011, the accepted upload proceeds to rewrite the `firmware` partition and reboot.

## Impact
An adjacent LAN attacker who reaches the management interface of a device with its factory password — or anyone
who obtains any web/admin credential, hijacks the plain-text cloud/CAPWAP channel or spoofs the AC — flashes an
arbitrary image: persistent root code execution, malware implant, permanent botnet membership or a bricked device.
There is also no anti-rollback protection, so withdrawn firmware versions can be re-installed.

## Suggested Remediation
1. Sign release images (e.g. an RSA/ECDSA signature verified with a public key stored in the bootloader or a
   read-only partition) and verify it inside `platform_check_image` before `mtd write`; remove the `--force` bypass and the fake "verify image success" path.
2. Fetch updates only over TLS with certificate validation (cloud client, AC) and take the image hash from the authenticated metadata, not the same channel.
3. Do not ship a default password: force a unique password on first setup and add anti-rollback (minimum version) checks.

## Emulation Verification
- **Setup**: full-system QEMU 10.2.1, `qemu-system-mips -M malta -cpu 24Kf -m 256 -accel tcg -kernel
  ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd <vendor squashfs tree as newc initramfs> -append
  "console=ttyS0,115200 rdinit=/init rootfstype=ramfs" -nic user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:18139-10.0.2.15:80`,
  started by `poc/emu/run_vm.sh` / `poc/emu/vmd.py` inside a private network namespace (bwrap `--unshare-net`). The vendor `/etc/preinit` → `/sbin/init`
  → `rcS S boot` ran unmodified; `mini_httpd` (pid 938, uid 0) served port 80. To mirror the provisioned AP152
  board configuration (`lib/ar71xx.sh:202`), `/tmp/sysinfo/board_name=ap152` and `/etc/fw_env.config`
  (`/dev/mtd1 0x00000000 0x10000 0x10000`, normally created at first boot by `etc/uci-defaults/30_uboot-envtools`)
  were set so `platform_do_upgrade_ap135` (`ap135.sh:142-153`) proceeded to `default_do_upgrade` (no authenticity
  check is involved; `fw_setenv` is commented out). Boot evidence in `emulation_evidence/` (S99 reached at 37.72 s,
  index page byte-identical to `/www/index.html`) corroborates normal startup.
- **Commands** (host side, in the namespace): `curl -i -X POST http://127.0.0.1:18139/cgi-bin/login --data 'opcode=1&username=admin&password=…'`,
  `curl -i 'http://127.0.0.1:18139/cgi-bin/devmanage?opcode=4&UPGRADE_RESET=0' -b 'stork=<token>' -F filename=@img_B.bin`,
  and `python3 poc/poc_web_upload.py --image img_B.bin` (full transcript in `poc/emu/http_transcript.txt`);
  guest-side observation via the console (`poc/emu/check.sh`, `write_test.sh`, `mon2.sh`). `sysupgrade.sh` output
  (`/tmp/upgrade.log`) was captured to the console prior to reboot.
- **Observed** (7 fresh boots; raw captures in `poc/emu/`):
  - wrong password → `{"result":"3"}`; `admin/admin` → `{"result":"1","token":"…"}` (factory-default credentials accepted on a factory-fresh rootfs, 7/7 boots);
  - upload **without** session → `{"result":"-1"}` and nothing stored (3/3 attempts); upload **with** that session → `{"result":"0","lanip":"192.168.188.253"}` (6/6 attempts);
  - `/tmp/upgrade_sw.bin` = the PoC image byte for byte (md5 of the first 14,942,208 bytes `87471c23…`) plus the 33-byte multipart closing delimiter;
  - vendor `platform_check_image`: PoC image rc=0, vendor `.ubin` rc=0, random 64 KiB file rc=1 ("missing rootfs");
  - unmodified chain `/bin/sh /var/upgrade-app /tmp/upgrade_sw.bin 0` → `/sbin/sysupgrade /tmp/upgrade_sw.bin` →
    "Performing system upgrade..." → `mtd -j /tmp/sysupgrade.tgz write - firmware` → "Upgrade completed" → "Rebooting system..." → `reboot: Restarting system`.

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Web upload stores the body and starts `/var/upgrade-app` (`parentcgi` 0x410c28) | confirmed (`ps`: both processes, root) |
| `platform_check_image` = magic scan only | confirmed (rc=0 for a file with no content beyond 3 magic values) |
| No signature step before `mtd write - firmware` | confirmed up to the `mtd write - firmware` invocation |
| Upload requires a login; default `admin/admin` works | confirmed (login 7/7, upload 6/6, no-session upload rejected 3/3) |

## References
- Firmware URL: https://download.level1.info/Project/Firmware/WAB-8011-V1-S-Build20191219100710.zip
- Firmware ID: B13-19
- Evidence: `image/`, `poc/` (PoC and emulation harness), `poc/emu/` (captured logs), `emulation_evidence/` (boot record)
