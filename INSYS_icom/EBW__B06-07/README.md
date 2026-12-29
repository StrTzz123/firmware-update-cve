# INSYS icom EBW 2.12.22 — Update chain without signature verification: forged system image accepted by the web updater and installed by the plain-HTTP auto update

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-354 Improper Validation of Integrity Check Value (also CWE-345, CWE-319) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (plain-HTTP `auto_update` on-path/server path when enabled; `7.2` `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` for authenticated admin Web upload) |
| Affected firmware | `Update_EBW_2.12.22_Monitoring_2.6.3.zip` (system_EBW_2.12.22 / system_EBW_L_2.12.22 / data_EBW_2.12.22 / Monitoring_2.6.3) |
| SHA-256 | f4c9a060d7a5dbf3aa28876812b467eb9a6d7d764cab9103ef28133b8e4c75c5 |
| Vendor | INSYS icom GmbH (EBW-H100/E100/W100/WH100/L100) |
| Firmware ID | B06-07 |
| Report date | 2026-12-29 |

## CVE Submission Summary
INSYS icom EBW routers accept and install firmware update images with no cryptographic signature or authenticity check: integrity relies solely on keyless CRC32 values and MD5 checksums delivered alongside the image. Both the web updater and the unauthenticated plain-HTTP automatic updater flash attacker-supplied images into `/dev/mtd_initramfs`, yielding root-level code execution at boot; full-system QEMU testing confirmed that a forged image with recomputed CRC32 values was written to flash via the vendor web form and installed by `auto_update` from a fake HTTP server.

- **Affected Product & Firmware:** INSYS icom EBW (EBW-H100/E100/W100/WH100/L100), firmware `2.12.22` (`Update_EBW_2.12.22_Monitoring_2.6.3.zip`, SHA-256 `f4c9a060d7a5dbf3aa28876812b467eb9a6d7d764cab9103ef28133b8e4c75c5`).
- **Vulnerability Type & CWE:** Improper Validation of Integrity Check Value / Missing Authentication of Firmware (CWE-354, CWE-345, CWE-319). CVSS 3.1: 8.1 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `lib/libmoros.so` update handlers shared by `cgi_c_update` / `cgi_c_write_image`, `auto_update`, and `write_flash` (writing directly to `/dev/mtd_initramfs`).
- **Attack Vector & Preconditions:** Network/on-path attacker or compromised update server intercepting plain-HTTP `auto_update` downloads (enabled on WAN connect), or an attacker convincing an administrator to upload a forged update file; no device credentials needed on the network path.
- **Confirmed Impact:** Installation of an arbitrary attacker-controlled kernel and root filesystem running as root at boot, enabling persistent full device compromise, traffic/VPN interception, and downgrade attacks.

## Summary
Every firmware update path of the EBW router (web upload, automatic update, CLI, SMS-triggered update)
ends in `lib/libmoros.so` writing the supplied file straight into the boot flash partition
(`/dev/mtd_initramfs`) without any authenticity check. The image format carries only two keyless CRC32
values, the web UI merely *displays* an MD5 for the administrator to compare by eye, and the auto updater
fetches `<N>.system.tar.gz` with `wget http://` and compares the image against an `.md5` file shipped in the
same tarball. An attacker who controls or intercepts the update download (update server / on-path attacker
while automatic update is enabled, which also runs "every time after connecting to WAN"), or who hands an
update file to an administrator, therefore installs an arbitrary kernel + root filesystem that runs as root
at the next boot. Dynamic testing in full-system QEMU confirmed this: a forged system image (edited kernel,
CRC32 recomputed) was flashed through the vendor web form, and the vendor `auto_update` installed the same
image fetched over plain HTTP from a fake update server and rebooted.

## Vulnerability Details
**Image format — no signature field.** `system_EBW_2.12.22` is a 64-byte U-Boot legacy image header plus a
gzip kernel. The vendor uses the old PPCBoot/U-Boot-1.x field order (`hcrc` at offset 4, `time` at 8,
`size` at 12, `load`/`ep` at 16/20, `dcrc` at 24, name at 32..59): the only integrity values are
`hcrc a21207e7` (CRC32 of the header) and `dcrc 0b7ddbe1` (CRC32 of the payload); both were recomputed and
match, and no RSA/ECDSA/HMAC/signature structure exists in any of the four images.

![image](image/1.png)

**Device-side code — `initramfs/lib/libmoros.so` (1,137,456-byte stripped ARM ELF).** All update applets and
CGIs (`usr/bin/write_flash`, `usr/bin/auto_update`, `var/web/cgi_c_update`, `cgi_c_write_image`, ...) are
symlinks to this library. The strings above are the complete "verification" of the web path:
`cgi_c_update` stores the upload as `/tmp/update/image`, writes `/tmp/update/image.md5` (MD5 of the *uploaded
file itself*), shows it to the user, and `cgi_c_write_image` re-checks that the staged file still has that
MD5 (`md5sum -c` — a self-consistency check) and then runs `write_flash /tmp/update/image /dev/mtd_initramfs`.
The two "Update failed" strings are a format/model check (uImage magic / name), not an authenticity check.
The web text confirms the design: the MD5 is meant for manual comparison.

![image](image/3.png)

**Auto update — plain HTTP, checksum from the same channel.** `auto_update` builds
`http://<uri>/<serial>/<N>.<type>.tar.gz` (fallbacks `<uri>/<MAC>/...` and `<uri>/...`), downloads it with
`wget -T 120 http:// ... -q`, untars it, and accepts the image when `md5sum /tmp/update/<type>` equals the
`<type>.md5` from the same tarball; it then flashes the partition and reboots. There is no anti-rollback
check: the device simply probes for the next numbers, so a server can also serve an older image.

![image](image/2.png)

**No verification code anywhere.** A scan of all 430 regular files of the extracted rootfs found none of
`RSA_verify`, `EVP_Verify`, `EVP_DigestVerify`, `ECDSA_verify`, `RSA_public_decrypt`; `openssl` is only used
for symmetric Blowfish (`bf -d -k %s`) on configuration backups. The CRC32 present in `libmoros.so` (reflected
polynomial constant at file offset `0x11456C`) is standard zlib CRC32 code used for the uImage checksum.

**Boot chain and update targets.** Boot proceeds via `etc/rc` → `usr/bin/startup_rsmall` (e.g. lines 77–78
handle the web password file); automatic update is scheduled from `etc/crontab:1` and runs on WAN connect.
In this image's partition mapping `/dev/mtd_initramfs` is `/dev/mtd13`, `/dev/mtd_cramfs` is `/dev/mtd14`,
configuration is mtd15, and OEM data is mtdblock16; all update paths converge on the same unauthenticated
`write_flash` target `/dev/mtd_initramfs`.

## Proof of Concept
1. `python3 -I poc/unpack.py <zip> _work` — unpacks the zip, strips the uImage headers, extracts the initramfs
   (XZ/newc at 0x3409BC of the kernel image) with the standard library only.
2. `python3 -I poc/forge_image.py _work/zip/system_EBW_2.12.22 forged_system` — replaces the kernel banner
   `(user@morossdk)` with `(pwned@lab.poc)` (same length), re-creates the gzip stream and recomputes `size`,
   `dcrc` and `hcrc`. Result: 3,296,269 bytes, MD5 `155e9b5c3b87784330b3db6581111876`, name still `RSMALL_Kernel`.
3. Web path (authenticated session): `POST /cgi_c_update` multipart field `update` = forged image → the device
   answers with the MD5 and a one-button form; `POST /cgi_c_write_image` with its only field `type=k` →
   `/dev/mtd_initramfs` now holds the forged image (MD5 read back from the partition).
4. Auto-update path (no credentials, network attacker): answer the device's `GET /ebw/<serial>/46.system.tar.gz`
   with a tarball containing the forged image as `system` and `46.system` plus matching `.md5` files; the
   device logs "Update succeeded, new system image installed" and reboots.

![image](image/4_emulation.png)

## Impact
An on-path attacker or a malicious/compromised update server gets persistent full control of every router
with automatic update enabled, without credentials and without user interaction; an administrator tricked
into uploading a crafted "vendor" file (the MD5 shown by the device proves nothing) is compromised the same
way. The attacker's kernel and root filesystem run as root at the next boot: backdoor access to all routed
traffic and VPN tunnels, configuration and credentials, and a foothold for attacks on the connected
automation network. As the device only probes for the next number and never compares versions, an older
image can be served as well, enabling downgrade attacks.

## Suggested Remediation
1. Sign every update image (e.g. Ed25519/RSA-PSS or an `openssl dgst`-verifiable detached signature over the
   payload) and verify it in `libmoros.so` against a public key stored in the device *before* any
   `write_flash`/`flashcp`/`dd`, in all paths (web, auto update, CLI, SMS, OEM, ExtApp).
2. Serve auto updates over HTTPS with certificate validation (or pin the update server certificate), do not
   trust `.md5` files from the same channel, and refuse images whose version is lower than the installed one.
3. Replace MD5/CRC32 by SHA-256 at least, and remove the shipped default HTTP password.

## Emulation Verification
Tested in full-system QEMU (`qemu-system-arm -M virt -cpu cortex-a15`, QEMU 10.2.1) running the unmodified
vendor userland and update binaries from the extracted initramfs.

* **Vendor userland boot:** the vendor user space of both system image variants (E100/H100/W100/WH100 and
  L100) starts unmodified from the extracted initramfs with a Linux 6.1.100 kernel enabling OABI compatibility
  (the vendor binaries are ELDK 4.1 / glibc 2.3.5 OABI builds). Vendor `thttpd` listens on port 80 (and
  `stunnel` on 443); an unauthenticated `GET /` returns `401 Unauthorized` (`WWW-Authenticate: Basic realm="."`).
* **PoC setup (`emulation_evidence/poc/`):** same kernel and initramfs, plus a test init script
  (`poc/emu_lab.py`, text in `lab-init.txt`) that prepares a volatile 16 MiB QEMU `mtd-ram` flash with the
  vendor system/data images and the firmware's default `/etc`, and starts a root shell on a second UART used
  to drive the test. The vendor programs and web files were not modified. QEMU and a fake update server run in
  a loopback-only `unshare -Urn` namespace, so the device's only reachable network peer is the attacker server.
  For test harness access, the web password file was set to a lab password via the firmware's own
  `htpasswd_changed` mechanism (`startup_rsmall:77-78`) and plain HTTP was used.
* **Commands** (preparation of `_work/lab` in `poc/README.md`; QEMU 10.2.1, two sequential single-VM runs — `run1_web_upload` and `run2_autoupdate`, since the web PoC ends by triggering an auto-update reboot while the auto-update script checks a fresh single-boot `console.log` for its bad-MD5 control):

```sh
# Run 1: Web upload + write_flash verification (emulation_evidence/poc/run1_web_upload/)
unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu_lab.py --work _work/lab --out _work/out1 \
    --forged _work/lab/system_EBW_2.12.22_forged --hash 4aVoS990iF9vg --ttl 1800' &
python3 -I poc/poc_run.py _work/lab/ctl.sock _work/out1/console.log _work/lab/system_EBW_2.12.22_forged _work/out1/transcript.txt labpass
python3 -I poc/emu_ctl.py _work/lab/ctl.sock '{"op":"stop"}'

# Run 2: Fresh VM for plain-HTTP auto_update bad-MD5 control + matching-MD5 install (emulation_evidence/poc/run2_autoupdate/)
unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu_lab.py --work _work/lab --out _work/out2 \
    --forged _work/lab/system_EBW_2.12.22_forged --hash 4aVoS990iF9vg --ttl 1800' &
python3 -I poc/poc_autoupdate.py _work/lab/ctl.sock _work/out2/console.log _work/out2/transcript_autoupdate.txt labpass
python3 -I poc/emu_ctl.py _work/lab/ctl.sock '{"op":"stop"}'
```

* **Observed** (condensed from `emulation_evidence/poc/run1_web_upload/transcript.txt`; verbatim lines in the
  screenshot below):

```
GET / without credentials                        -> HTTP 401 Unauthorized
guest: head -c 3296269 /dev/mtd_initramfs | md5sum
      c53c010cd315fbbcbdd2e1b2843b48b7   -            (vendor image + 0xFF padding, before the attack)
POST /cgi_c_update   field "update" = forged image  -> HTTP 200, page text: "Die Datei wurde erfolgreich geladen.
      <br>MD5-Pr&uuml;fsumme  155e9b5c3b87784330b3db6581111876<br><br>Soll das System wirklich mit dieser
      Datei &uuml;berschrieben werden?" + <form method=POST action="cgi_c_write_image"> (hidden type=k)
guest: /tmp/update/image.md5 = md5sum /tmp/update/image = 155e9b5c3b87784330b3db6581111876
POST /cgi_c_write_image   type=k                   -> HTTP 200 "Update läuft, die Dauer des Updates wird ermittelt...."
guest: head -c 3296269 /dev/mtd_initramfs | md5sum
      155e9b5c3b87784330b3db6581111876   -            (= forged image)
guest: hexdump -C -n 64 /dev/mtd_initramfs            27 05 19 56 c3 8f 48 27 ... 00 32 4b cd ... 2c 2d 09 88
                                                    52 53 4d 41 4c 4c 5f 4b 65 72 6e 65 6c  "RSMALL_Kernel"
```

* **Auto update (`emulation_evidence/poc/run2_autoupdate/`: transcript, fake server log `httpd.log`, device log
  in `ttyAMA1.log`):** enabling automatic
  update in the vendor form and pressing "search for updates now" made the device request, with `Wget` over
  plain HTTP and without any credential, `/ebw/<serial>/12.data.tar.gz` (404), `/ebw/<MAC>/12.data.tar.gz`
  (404), `/ebw/12.data.tar.gz` (404) and `/ebw/<serial>/46.system.tar.gz` (forged tarball served). Control
  run with a non-matching `.md5`: the device's own `/var/log/auto_update` says `Update failed, MD5 checksum
  wrong` and nothing is written; run with the matching `.md5` from the same tarball: `Downloaded
  46.system.tar.gz` / `Update succeeded, new system image installed`, followed by `/sbin/reboot -d1 &`
  (the guest reboots). In an exploratory run the same channel also stored an attacker-supplied
  `config.txt` (`Update succeeded, new configuration stored`).

![image](image/5_emulation.png)

## References
- Firmware URL: https://download.centerdevice.de/2147793b-3b19-4926-a58f-fdafb7b99e03
- Firmware ID: B06-07
- Vendor update description (in the zip): `english_EBW_Update_2.12.22_Monitoring_2.6.3.pdf` (MD5 list)

