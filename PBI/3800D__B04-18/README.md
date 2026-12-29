# PBI 3800D (DXP3800D) — Unsigned firmware update runs a package-supplied updater as root; web credential file exposed; path-traversal file write in `upgrade.cgi`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); chain: CWE-538 (File and Directory Information Exposure), CWE-22 (Path Traversal) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` (8.8 `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` if the documented default web login is treated as no barrier) |
| Affected firmware | `38DR003F.zip` — `MAIN_VERSION:38PR003E PBIAPP:3E FPGA:0217 KERNEL:02 MODULES:02`, web application `CB710002` |
| SHA-256 | `9703b6f9994c8581f798da52147f29d22dcb6f5293685b581b858078bd2ec3e5` |
| Vendor | PBI (PBI Digital Headend) |
| Firmware ID | B04-18 |
| Report date | 2026-12-29 |

## Summary

The firmware update chain of the PBI 3800D DVB-T modulator (Renesas SH-4, web UI Apache 1.3.39) has no signature or hash verification at any point. A
package dropped into the upload directory `/var/ftp/pub` (web upload, FTP, USB) is unpacked by the vendor script `forceupgrade`, and a script shipped
inside the package (`target/main/forceupgrade`, `master_upgrade`, `upgrade`) is copied to `/bin` and executed as root *before* the only check — a
5-character model-prefix comparison — runs. The web upload endpoint is protected by HTTP Basic auth, but its user file `htdocs/.passwd` is
downloadable without login and holds a DES-crypt hash of the vendor-documented default password `root` / `12345`. `cgi-bin/upgrade.cgi` additionally
builds its output path from the client-supplied multipart filename without filtering `/`, so the same web user can write files as `nobody` outside the
upload directory. Attacker model: network access to TCP/80 of the device (default IP 10.10.70.48) with the default credential — or anyone who can
place `target.tgz` in `/var/ftp/pub`.

## Vulnerability Details

All paths are inside `38DR003F.zip`; `3800D.tgz` is the upgrade package, `target.tgz` the installed system tree (Apache, CGIs, main application
`CB7102.bin`, scripts). SH-4 addresses are virtual addresses.

**1. No verification in the update chain (CWE-347).** Web: `htdocs/js/upgrade.js:100` submits the multipart form to `../cgi-bin/upgrade.cgi`, which
stores the file as `/var/ftp/pub/<filename>`; the "Upgrade" button posts `reboot=submit` to `../cgi-bin/upgrade0.cgi` (`upgrade.js:134-153`), an IPC
message to `/root/CB7102.bin` (started by `config/rcS:38`; the binary contains the command strings `forceupgrade &` and `master_upgrade &`).
`target.tgz!target/main/forceupgrade:8-24` then runs `tar -xvf /var/ftp/pub/target.tgz; chmod 777 -R ...` and, if the archive contains
`target/main/forceupgrade`, does `mv .../forceupgrade /bin; chmod 777 /bin/forceupgrade; /bin/forceupgrade` — lines 13-24 precede the version
comparison of lines 47-55, which only compares `${LINE:0:5}`. The 3800D upgrade script is built the same way: `3800D.tgz!target/upgrade:30-31` copies
the package's own `versionc` to `/bin`, line 37 tests `if [ $ret == -1 ]` against a process exit code (never negative, so the "chip type" branch
cannot trigger), and lines 54-66 replace `/bin/upgrade` with the package's copy and run it. Lines 92-99 write the kernel with
`flash_eraseall /dev/mtd1; flashcp /var/target/kernel/vmlinux.ub /dev/mtd1`, lines 70-118 `mv` the application, FPGA image and kernel modules into
place, line 124 reboots.

![image](image/2.png)

The kernel images carry a legacy uImage header with two CRC32 values only (`hcrc 0xc5f5715f`, `dcrc 0x3e3e94b7`, both recomputed OK —
`poc/evidence/static/uimage_header.txt`); none of the three update scripts contains a hashing, signature or certificate command, and no key or
manifest is shipped (`poc/evidence/static/sha256_and_listing.txt`).

**2. Basic-auth user file under DocumentRoot (CWE-538).** `conf/httpd.conf:956-961` protects `/cgi-bin/` with `AuthType Basic`,
`AuthUserFile /usr/local/apache/htdocs/.passwd`, `Require valid-user` — the file lives in the DocumentRoot (`httpd.conf:284`) and the only deny rule
covers names matching `^\.ht` (`httpd.conf:392-396`). `GET /.passwd` therefore returns `root:TfPLrFHU9Cqvo` (19 bytes, dated 2011-12-09) to any
client. The 13-character DES-crypt hash is recovered in under 6,000 dictionary guesses: `12345` (`poc/evidence/static/dictcheck.txt`) — the same
credential the vendor prints in the upgrade note shipped in the ZIP ("Use root as login name and 12345 as password",
`poc/evidence/static/vendor_doc_credentials.txt`). `.oem-passwd` (`OEM:yeQayCbpESbGg`) is equally exposed.

![image](image/3.png)

**3. Path traversal in `upgrade.cgi` (CWE-22).** `cgi-bin/upgrade.cgi` (13,524 B, SH-4, not stripped): `main` @0x4019b4 only does
`puts("Content-type: text/html\n"); uploadFile();`. `uploadFile` @0x4014d0 reads `CONTENT_LENGTH` bytes, locates `filename="` (memcmp @0x401660),
copies the quoted value (`strncpy` @0x4016ee) and reduces it with `strtok(name, "\\")` @0x401700-0x40172e — the delimiter literal at 0x401d38 is a
single backslash, so only Windows-style paths are cut to a basename. The result is passed unchecked to `sprintf(path, "/var/ftp/pub/%s", name)`
@0x401770 (format literal 0x401d3c) and `fopen(path, "wb")` @0x4017ec, `fwrite` @0x401874/0x4018f2.

![image](image/1.png)

The CGI runs as `nobody` (`httpd.conf:250-251`), so writes succeed where `nobody` may write: `/var/ftp/pub` (`rcS:12`, mode 777), `/tmp`, and the
whole Apache tree, which `target.tgz` records as `nobody:nobody` (directories 0755, files 0744, including every CGI) and which `forceupgrade:77` even
makes `chmod -R 777`. Overwriting an existing CGI would keep its executable mode and turn the write into code execution as `nobody` (inferred from
`fopen("wb")` semantics; no payload was executed); root-owned locations are refused (verified, see below).

## Proof of Concept

Web credential file and traversal write — `poc/poc_web.py`, as run against the emulated device:

```sh
python3 -I poc/poc_web.py http://<device>:80 --user root --password 12345
# GET /.passwd                 -> 200, "root:TfPLrFHU9Cqvo" (no credentials)
# POST /cgi-bin/upgrade.cgi    -> 401 without credentials, 200 with root:12345; multipart
#                                filename="../../../usr/local/apache/htdocs/poc_b04_18.html"
# GET /poc_b04_18.html         -> 200, the uploaded marker, no credentials
```

Unsigned package (not run end to end, see below): build a tar named `target.tgz` whose `target/main/forceupgrade` is an arbitrary script (as in
`poc/emu/l2_unsigned_update.sh:38-50`), upload it on the Upgrade page as `target.tgz` and press "Upgrade" — or copy it to `/var/ftp/pub` over FTP/USB.
`forceupgrade:13-24` executes it as root before any check.

## Emulation Verification

The vendor kernels (STi7105 PDK7105, Linux 2.6.23) do not start on QEMU's only SH-4 machine (`r2d`; both uImages silent on both serial ports,
`emulation_evidence/README_run.md`), and the IotAgentQemu harness reports `UnsupportedArch` (`emulation_evidence/boot.json`). Two levels were run for
this report (`poc/emu/reproduce.sh <scratch>`, raw outputs in `poc/evidence/`):

**Level 1 — full system, `qemu-system-sh4 -M r2d`** with the TuxBoot SH4 kernel and an initramfs that contains the unmodified vendor Apache 1.3.39
tree, `httpd.conf`, `cgi-bin` and `htdocs` from `target.tgz` (sha256 equal inside the guest, `poc/evidence/level1/guest-files.sha256`), the `rcS`
layout (tmpfs `/var`, `/var/ftp/pub` 777) and the tar-recorded ownership. Paths abbreviated:

```sh
qemu-system-sh4 -name B04-18-SH4-poc -machine r2d -m 64M -accel tcg -no-reboot -display none -monitor none \
  -serial file:out/scif0.log -serial file:out/console.log -kernel emu/kernel/zImage -initrd emu/guest-poc.cpio.gz \
  -append 'console=ttySC1,115200 noiotrap rootfstype=ramfs rdinit=/init panic=-1 loglevel=7' \
  -netdev user,id=lan,restrict=on,ipv6=off,net=10.10.70.0/24,host=10.10.70.2,hostfwd=tcp:127.0.0.1:40035-10.10.70.48:80 \
  -device rtl8139,netdev=lan,addr=02,mac=52:54:00:04:18:02      # then curl / poc_web.py -> 127.0.0.1:40035
```

![image](image/4_emulation.png)

Observed (`poc/evidence/level1/*.raw`, `fs-evidence.txt`, `poc_web.log`, exit 0): `GET /.passwd` → `200 OK`, 19 bytes `root:TfPLrFHU9Cqvo`;
`GET /.oem-passwd` → 200, 18 bytes. `POST /cgi-bin/upgrade.cgi` → `401 Authorization Required`, `WWW-Authenticate: Basic realm=" "` both without
credentials and with a wrong password (Apache logs `password mismatch`). With `root:12345` the benign control upload lands in
`/var/ftp/pub/poc_plain_3800D.tgz` (`nobody:nobody`, 0644) and the traversal filename creates `/usr/local/apache/htdocs/poc_b04_18.html` (23 bytes,
exactly the marker, owner `nobody`; `poc_web.py` writes a second one the same way) and `/tmp/poc_b04_18_tmp.txt`; `GET /poc_b04_18.html` → 200 with
the marker. The same request aimed at `../../../etc/poc_b04_18_root_owned` creates nothing (`/etc` is root-owned). httpd children run as
`nobody nobody`; the vendor files are unchanged afterwards.

**Level 2 — `qemu-sh4` user mode**, the unmodified vendor `forceupgrade` script (sha256 `2ccce83e…6f358b`) as uid 0 in a bubblewrap jail, Debian SH-4
BusyBox standing in for the device BusyBox, with a crafted unsigned `/var/ftp/pub/target.tgz`:

```sh
bwrap --unshare-all --die-with-parent --uid 0 --gid 0 --ro-bind <jail> / --dev /dev --ro-bind /proc /proc \
  --bind <jail>/bin /bin --bind <jail>/tmp /tmp --bind <jail>/var/ftp/pub /var/ftp/pub --chdir / -- \
  /emu/qemu-sh4 /emu/real/bin/busybox sh /tmp/run.sh          # run.sh: sh /bin/forceupgrade
```

![image](image/5_emulation.png)

Observed (`poc/evidence/level2/l2_unsigned_update.log`): the vendor script unpacks the package (`target/main/forceupgrade`, `CB7102.bin`, `version`
are listed by its `tar -xvf`), replaces `/bin/forceupgrade` (now `-rwxrwxrwx`, 339 bytes, first line `#!/bin/sh` of the attacker file) and runs it:
`[pkg-script] package-supplied script is running: uid=0 … argv0=/bin/forceupgrade`; the marker file exists afterwards. No vendor check ran before the
package's code.

| Static claim | Dynamic result |
|---|---|
| `.passwd` served from DocumentRoot, no login | confirmed (200, hash body) |
| `/cgi-bin/` behind Basic auth, default `root`/`12345` | confirmed (401 without, 200 with) |
| `upgrade.cgi` writes `/var/ftp/pub/<name>` with `/` kept | confirmed (file outside the directory, read back) |
| CGI identity `nobody`, root-owned paths refused | confirmed (`ps`, `/etc` write absent) |
| `forceupgrade` runs the package's own script before any check | confirmed (Level 2) |

Not verified: the IPC hand-off `upgrade0.cgi` → `CB7102.bin` → `forceupgrade &` (the main application exits at once without the STMicro drivers:
`Unable to find stsys device`), the real `flashcp`/reboot step, the vendor kernel, and whether the FTP server (`vsftpd`, configuration not in the
archive) accepts anonymous uploads. The shebang of the executed script is handled by the lab's trampoline (`poc/emu/xh.go`), a property of the jail,
not of the device.

## Verification notes

Re-verified from the archive (read-only): every line number, address and string quoted above, the tar ownership/modes, the uImage CRC fields and the
absence of verification commands. Deviations from the earlier analysis (`state/batch_04_reports/B04-18/report.md`, verdict `NO_VERIFY` — confirmed):

1. `upgrade.cgi` is **not** unauthenticated: `httpd.conf:956-961` requires Basic auth for the whole `cgi-bin/` directory (the earlier report listed
   only `Allow from all` from lines 590-595 and missed lines 956-973; the queue's `first_hit` repeats the error). The real pre-auth weakness is
   the downloadable credential file plus a documented default password.
2. The web server does **not** run as root: `User nobody` / `Group nobody` (`httpd.conf:250-251`). The traversal is therefore an arbitrary write as
   `nobody`, not as root; the earlier example `/var/ftp/pub/../../root/5200p.bin` resolves to the non-existent `/var/root` (two `..` reach `/var`,
   three are needed for `/`) and `/root` is not writable by `nobody`.
3. The password behind `.passwd` was not identified before; it is `12345` (DES crypt, dictionary check) and is printed in the vendor document inside
   the ZIP. The `versionc` exit code was not reproduced: the real binary under `qemu-sh4` with a non-device `/proc/version` exits with code 1
   (`poc/evidence/static/versionc_qemu_sh4.txt`), still never `-1`; the point is moot because `versionc` itself comes from the package.
4. A first emulation attempt used `../../` and produced a 404; this was a PoC error (point 2), not a mitigation, and was corrected to `../../../`.

## Impact

A network attacker who can reach the web UI logs in with `root`/`12345` (or recovers it in seconds from the unauthenticated `/.passwd`), uploads a
crafted `target.tgz` or `3800D.tgz` and triggers the upgrade: the package's own script runs as root before any check — persistent full control of the
device (replaced application, kernel and modules written to flash, or a bricked unit). Independently, `upgrade.cgi` lets the same user write arbitrary
files as `nobody` outside the upload directory, including the web tree, the Apache configuration and the executable CGIs. `rcS` also enables telnetd
and vsftpd by default, so the same credential is likely valid there as well.

## Suggested Remediation

1. Sign every update package (e.g. Ed25519/RSA-2048 over a manifest of all archive members) with a key held only by the vendor, verify it with code
   and public key stored in the device image — never inside the package — before anything is unpacked, and refuse to continue on failure.
2. Stop executing anything shipped in the package: remove the `cp /var/target/versionc /bin`, `cp … /bin/upgrade; /bin/upgrade` and
   `/bin/forceupgrade` self-replacement blocks, replace the string comparisons with a real model/version policy, and drop every `chmod 777`.
3. Web hardening: move `.passwd`/`.oem-passwd` out of `DocumentRoot` (or deny `<Files ~ "^\.">`), force a unique password at first login and drop DES
   crypt; in `upgrade.cgi` reject names containing `/`, `\` or `..` and restrict them to the expected package names; run Apache and the CGIs as a
   dedicated user without write access to the web tree; do not enable telnetd/anonymous FTP by default.

## References

- Firmware URL: https://data.nag.wiki/PBI/Software/3800D/Single/38DR003F.zip
- Firmware ID: B04-18 (`downloads/batch_04/pbi/38DR003F.zip`)
- `DXP3800D of PBI Digital Headend Product Upgrade Procedure V1.4.doc` (inside the ZIP)
- Evidence and scripts: `poc/README.md`, `poc/evidence/`, `emulation_evidence/` (Codex base run)
