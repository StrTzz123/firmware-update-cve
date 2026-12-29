# PTZOptics Move SE 20X — Firmware update has no signature verification: an uploader-declared MD5 is the only check before the whole boot chain and OS are reflashed

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-345 (Insufficient Verification of Data Authenticity), CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated web administrator session; Scope Unchanged on same camera OS authority) |
| Affected firmware | `V60SS_F63.HI_V9.1.44_20260819_pri.img` (SOC 9.1.44, DeviceName V60SS, DeviceModel F63) |
| SHA-256 | `0ebfef5a2231529fe7028492756092eea6398ac82916ae265dedcff95d0c75cc` |
| Vendor | PTZOptics |
| Firmware ID | B05-08 |
| Report date | 2026-12-29 |

## Summary
The firmware update path of the PTZOptics Move SE 20X (SigmaStar SoC, eMMC, armhf) accepts any
package that is uploaded through the web interface: there is no signature, no vendor public key
and no manifest check anywhere in the chain. The only integrity check on the web entry point is
an MD5 that the **uploader declares** in the same request (`Content-MD5`), which the CGI compares
with `md5sum` of the stored file. A matching hash makes `param.cgi` raise `/dev/mtd_upgrade`; the
vendor `upgrade` daemon then unpacks the package over the live root filesystem, writes the boot
loader, recovery kernel and recovery rootfs partitions, reboots into recovery, and
`restore_upgrade_emmc.sh` reflashes every remaining partition unconditionally. An attacker who
can reach the camera's web UI and authenticate (factory-default `admin/admin` is shipped in the
image) therefore gets persistent, full control of the device, including arbitrary files written
into the running system before the first reboot.

## Vulnerability Details
**Update flow (web entry point).** `lighttpd` 1.4.56 (vendor build, runs as root:
`lighttpd.conf:67-68` commented) protects `/cgi-bin/*` with HTTP Digest and executes
`/customer/www/cgi-bin/param.cgi` (also linked as `upload.cgi`, `xhr.cgi`, ...). The upload is a
`multipart/form-data` POST with the fields `Content-MD5` and `filename`
(`www/js/contactAPI.js:1572-1583`, `www/js/hisApplicationContext.js:4212-4213`).

![image](image/3.png)

**Only check = uploader's own hash.** In `upload_postHandle` (0x393e5) the CGI builds the path
`/userdata/<filename>`, copies the `Content-MD5` part value and calls `check_content_m5d`, which
runs `/usr/bin/md5sum <path>` through `popen()` and compares the upper-cased 32 hex characters
with `strncmp` (0x390b6-0x3919e). On a match it runs `system("touch /dev/onvif_upgrade_flag")` and
`system("touch /dev/mtd_upgrade")` - no signature, key, or vendor identity is ever consulted.

![image](image/1.png)

**Flashing.** `/customer/upgrade` (started by `vhd_start.sh:206`) polls the flag
(`mtd_upgrade_func` 0x1ce60: `access("/dev/mtd_upgrade")` at 0x1cfc2, takes any `/userdata/*.img`).
Its `emmc_upgrade_NT98530` (0x15e50) runs `execl("/usr/bin/unzip","unzip","-o",pkg,"-d","/")` at
0x15fd8 - dropping the package content over `/` of the running system - then
`/customer/check_allow_upgrade.sh`, then `dd if=/dev/MBOOT of=/dev/mmcblk0boot0`,
`dd if=/dev/RECOVER of=/dev/mmcblk0p4`, `dd if=/dev/rootfs-recovery.img_s of=/dev/mmcblk0p5`,
`fw_setenv upgrade 1` and `system("sync && reboot")`. The recovery system then executes
`/home/restore_upgrade_emmc.sh`, which only tests the exit code of `unzip`:

![image](image/2.png)

The downgrade guard is disabled too: the version comparison in `check_allow_upgrade.sh:39-54` is
commented out and the only gate in mode 4 is `/dev/compatible_version_flag`, a file that the
package itself provides. `RSA/ECDSA/openssl/signature/X509` do not occur in `param.cgi`,
`upgrade`, `libmtd_upgrade.so`, `dfu` or `vhd_app` (re-checked; `vhd_app` links `libcrypto` but
only uses MD5), and the vendor package contains no signature or key file.

Other entry points with the same weakness (static only, see original analysis): TCP 5555
`upgrade` protocol (plaintext credentials compared with `/data/passwd.conf`, client-declared MD5),
USB UVC (`vhd_app`), USB stick recovery image (magic/CRC only), FOTA flags.

## Proof of Concept
`poc/` reproduces the web entry point on the server without a device (see the next section for the
captured output):

```sh
cd <report_dir>
python3 -I poc/unpack.py all /home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_05/ptzoptics/V60SS_F63.HI_V9.1.44_20260819_pri.img _work
bash poc/l2_param_cgi.sh "$PWD/_work" "$PWD/_work/jail2" "$PWD/_work/poc_l2"   # unmodified param.cgi under qemu-arm
python3 -I poc/disasm.py _work/customer/www/cgi-bin/param.cgi upload_postHandle   # listing used in image/1.png
python3 -I poc/xref.py  _work/customer/upgrade str 0x49548 0x47548 0x476bc      # xrefs in the stripped daemon
python3 -I poc/xref.py  _work/customer/upgrade dis 0x1ce60 0x640                 # mtd_upgrade_func
```

Against an authorized lab camera the same request is (the hash is the attacker's own):
`md5sum evil.img`, then `curl -k --digest -u admin:admin -F "Content-MD5=<md5>" -F
"filename=@evil.img" http://<camera>/cgi-bin/param.cgi` -> `{"Response":{"Result":"Success"}}`.
The PoC package `V60SS_F63.HI_V9.1.44_poc.img` has the vendor container layout with attacker
text in `dev/MBOOT`, `dev/RECOVER`, `dev/rootfs-recovery.img_s`, an empty
`dev/compatible_version_flag`, and an extra file `etc/poc_marker_B05-08`.

## Emulation Verification
**Level 2 - qemu-user, confirmed** (`poc/l2_param_cgi.sh`). The unmodified vendor `param.cgi`
(sha256 `50674c401485a7ed3f670d456fff7f215f9224ea70d9b6499d95c070bcf53975`) and the vendor busybox
run under `qemu-arm` 10.2.1 inside a bwrap jail that maps `/customer`, `/config`, `/data_ext`
and an empty `/userdata` (`/usr/bin/md5sum` is the host binary because the CGI calls it via
`popen()`). Observed: wrong `Content-MD5` -> `Content-MD5 String Miss Match`, no flag; the
unsigned attacker package with its own hash -> `{"Response":{"Result":"Success"}}`,
`/dev/mtd_upgrade` and `/dev/onvif_upgrade_flag` created; the daemon's `unzip -o <pkg> -d /`
inflates the attacker's files into `/dev` and `/etc` of the live system; the vendor gate script
answers `compatible_version_flag exist,upgrade!` (exit 1 = allowed).

![image](image/4_emulation.png)

**Level 1 - full-system QEMU, partially confirmed.** The vendor userland boots unmodified on
`qemu-system-arm -M virt` (Cortex-A15, TCG) with the Debian `vmlinuz-6.1.0-50-armmp` kernel and an
initramfs built from the vendor partitions (`poc/build_initramfs.sh`; lab-only additions: a
second serial console, a `/sbin/reboot` hook, a lighttpd config copy with `server.errorlog`).
Vendor `lighttpd` (80/443) and `upgrade` (TCP 5555) come up, `GET /` returns the login page, the
factory-default `/data/passwd.conf` is present after boot, and a CGI request without credentials
is refused with a SHA-256 Digest challenge. The authenticated upload was **not** exercised in the
full system: the emulated vendor lighttpd rejected every Digest login tried with `admin/admin`
(stock client and 7 hand-built variants), so the driver `poc/emu_poc.py` stops there.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| `param.cgi` compares only the uploader's `Content-MD5` | Confirmed (Level 2): mismatch rejected, match accepted |
| Match raises `/dev/mtd_upgrade` -> upgrade triggered | Confirmed (Level 2): flag files created |
| Daemon unpacks the package over `/` | `unzip -o <pkg> -d /` run as the daemon does; files written (Level 2). The daemon's own `access()`/`dd` path not executed |
| Gate opened by the package's own flag file | Confirmed (Level 2): `check_allow_upgrade.sh` exit 1 |
| `dd`/`simg2img` to eMMC, recovery boot | Not executed: no eMMC device in QEMU or in the jail (static evidence only) |
| Factory default `admin/admin` works on the web UI | **Not confirmed**: file is present in the guest, but Digest login was rejected in emulation (cause unresolved) |
| TCP 5555, USB and FOTA entry points | Not emulated |

Raw captures: `emulation_evidence/poc_l2/` (transcript, CGI responses, PoC package) and
`emulation_evidence/poc_fullsystem/` (transcript, serial console, QEMU command line); the earlier
boot-only run is in `emulation_evidence/` (`README_run.md`, `netstat.txt`, `verification.txt`).

## Verification notes
Everything below was re-derived from the firmware with the tools in `poc/`; differences from
`state/batch_05_reports/B05-08/report.md` are marked.
- `param.cgi` (unstripped): `check_content_m5d` is at 0x39081 in the symbol table (0x39080 code);
  its first argument is the `Content-MD5` part value, the second the stored path. The `mv %s%s %s`
  code at 0x39618-0x396ae lies inside `upload_postHandle` (0x393e5-0x39b05), as the report says.
- `upgrade` (stripped): `emmc_upgrade_NT98530` = 0x15e50, `mtd_upgrade_func` = 0x1ce60,
  `fw_setenv upgrade 1` at 0x16114 and 0x1658a (report: 0x16548/0x1658a). Addresses in the report
  are virtual addresses (file offset + 0x10000); they match.
- *Correction:* a web upload whose `Content-MD5` does not match is rejected and deleted
  (`rm /userdata/*.img`), nothing is staged. The report's "MD5 failure still ends up being
  flashed" applies to the TCP 5555 path only and was not re-verified here.
- *Correction:* `check_allow_upgrade.sh` has 54 lines; the commented-out version floor is at
  lines 39-54 (report: 44-73 / 47-50).
- *Correction:* the `*_img_s` images are standard Android sparse v1 images (chunk size in blocks,
  total size in bytes), not a vendor-specific variant; `poc/unpack.py` parses them as such.
- `restore_upgrade_emmc.sh` lines 13, 14, 22, 29, 35, 41, 49, 55, 67 and 85 are confirmed.
- Not re-verified: U-Boot RSA infrastructure, the UDP discovery/config protocol, the command
  injection in the `Dst-Path` branch, and the TCP protocol field layout.

## Impact
An authenticated web user (or anyone, where the default password is still in place) can install
arbitrary firmware: the IPL (`MBOOT`), U-Boot (`SBOOT`), kernel, rootfs and application
partitions are all replaced with attacker-controlled content, so the attacker obtains persistent
root on the camera - modified RTSP/ONVIF/NDI streams, a network foothold, or a bricked device.
Files from the package are also written into the running root filesystem (`unzip -d /`) before
the reboot, and the disabled version check allows downgrade to vulnerable releases.

## Suggested Remediation
1. Sign every firmware package (e.g. ECDSA/RSA over a manifest of all partition images) and
   verify it in the recovery environment against a public key stored in eFuse **before** any
   `unzip`/`dd`/`simg2img`; reject unsigned packages and never replace the verifier (`SBOOT`)
   with unverified content.
2. Replace the uploader-supplied `Content-MD5` with a digest from the authenticated manifest, and
   drop `/dev/compatible_version_flag` in favour of a signed, monotonic version field.
3. Force a unique admin password at first setup, do not ship `admin/admin`, and run `lighttpd`
   and the CGIs as an unprivileged user.

## References
- Firmware URL: https://downloads.ptzoptics.com/firmware/move-se-20x
- Firmware ID: B05-08
- Original static analysis: `state/batch_05_reports/B05-08/report.md`, `verdict.json`
