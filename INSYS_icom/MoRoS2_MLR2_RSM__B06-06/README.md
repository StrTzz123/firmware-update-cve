# INSYS icom MoRoS 2.12.22 (MoRoS2 / MLR2 / RSM) — Hard-coded Blowfish key lets a forged `config.bin` wipe and replace `/etc_flash` (root password, web credentials)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials), CWE-347 (Improper Verification of Cryptographic Signature), CWE-321 (Use of Hard-coded Cryptographic Key) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (7.2 with `PR:N` on a device that still has the factory-default web password, see Impact) |
| Affected firmware | `Update_MoRoS2_MLR2_RSM_Update_2.12.22_Monitoring_2.6.3.zip` (INSYS OS 2.12.22, Monitoring App 2.6.3) |
| SHA-256 | `7d721b432540c80ade798d8dab44343391f96d73aaf6d521c8053a1a8b503e08` |
| Vendor | INSYS icom |
| Firmware ID | B06-06 |
| Report date | 2026-12-29 |

## Summary
The "update firmware or configuration" function of INSYS OS 2.12.22 accepts a configuration archive (`config.bin`) whose only
proof of origin is that it decrypts with a Blowfish key hard-coded in `lib/libmoros.so` (`mu25c89wfvequ19n`, stored XOR-obfuscated
at file offset 0xd5b54). Nothing is signed and nothing is bound to the device. After decryption the stock CGI `cgi_c_write_image`
runs `rm -Rf /etc_flash/*` and copies the archive's `etc_flash/` tree onto the persistent configuration partition; the next boot
copies that tree over `/etc` (`shadow`, `passwd`, daemon flags, crontab) and installs the archive's `.htpasswd` as the web password.
Anyone who can use the web interface — on an unconfigured device this is the factory-default login `insys` / `moros`, verified
below — therefore obtains persistent root and can lock out the real administrator.

## Vulnerability Details
**Where.** All `/var/web/cgi_*` entries are symlinks to the multi-call binary `lib/libmoros.so` (ELF32 LSB ARM, stripped; in this
image virtual address = file offset). `thttpd` serves them as root: `/usr/bin/thttpd -p %d -d /var/web -c "cgi_*|index.*|app/*"
-u root -nos ...` (0xe5ca4). The only protection is HTTP Basic auth against `/var/web/.htpasswd` (0xe5df4).

**Factory-default web password.** `/etc/htpasswd_moros` is `insys:0NEbnaRFi3BNw` (DES crypt). `crypt("moros")` reproduces that
hash, and `usr/bin/startup_moros:71` installs the file as `/var/web/.htpasswd` whenever no changed password exists. The stock
firmware in QEMU answers `401 Unauthorized` without credentials and `200 OK` for `insys:moros`.

**Configuration-file update path (type `c`).**
1. `cgi_c_update` stores the upload as `/tmp/update/image`; its helper (0x84710-0x85184) derives the update type from the upload
   and hands it on in the query string as `message=` (read back at 0xb8fb0). For `c` (0xb902c) it de-obfuscates 16 bytes at
   0xd5b54 with `sub_68e98` (0xb9044), then runs
   `/cramfs/openssl bf -in /tmp/update/image -out /tmp/z -d -k %s` (0xb9068). A non-zero exit gives `INVALID_IMAGE`; this
   decryptability is the only check the file ever passes.
2. `cgi_c_write_image` reads `WWW_type`; after `md5sum -c /tmp/update/image.md5` (0xb9588, fail-closed, but the MD5 was written by
   the device itself at 0xb9094) it unpacks the archive (0xb9900) and compares the two magic lines with `/etc/config_magic`
   (0xb9908-0xb99c0; a `FORC` substring skips a mismatch), then executes `rm -Rf /etc_flash/*` (0xb9a7c) and
   `cp -a /tmp/etc_flash/* /etc_flash/` (0xb9a88) and copies the archive's `.htpasswd` to `/etc_flash/htpasswd_changed` (0xb9aa0).
3. `usr/bin/startup_moros` mounts the config partition at `/etc_flash` (line 55) and at every boot runs `cp -a /etc_flash/* /etc/`
   (line 62) and `cp /etc/htpasswd_changed /var/web/.htpasswd` (lines 65-66).

The key is obfuscated with a 4-instruction XOR chain (seed 0x78), i.e. it is a compile-time constant of the image, identical on
every device and recoverable by anyone who downloads the firmware:

![image](image/1.png)

![image](image/2.png)

![image](image/3.png)

**What is missing.** No signature, no MAC, no per-device secret and no vendor-side authorisation is involved: possession of the
firmware is sufficient to produce a file the device treats as an official configuration. Because the restored tree is copied over
`/etc` in full, it also carries `daemons`, `crontab`, firewall and VPN settings, so the attacker can enable remote login services
or schedule jobs in addition to setting the root password.

**Related weaknesses in the same code (same firmware, not the subject of this report).** A second hard-coded key
(`baicew4Esohph8Ve`, blob at 0xd5e8c) protects the extension-application image (type `e`, 0xb90a4-0xb912c); the vendor's encrypted
`Monitoring_2.6.3` package decrypts with it. System/data images (`k`, `d`) are only checked against an MD5 the device computes
from the uploaded bytes itself (0x850c0/0x85140, then `md5sum -c` at 0xb9588) before `write_flash` writes `/dev/mtd_initramfs`
(0xb9874) — the update chain has no signature verification at all. `auto_update` downloads over plain HTTP/FTP with an `.md5`
from the same server (0xd62e8, 0xd631c), and `usr/bin/connectivity.sh:14` contains a third fixed Blowfish key
(`FIXED_KEY="Soqu6eiFGicoc9uyofa9Eimo"`).

## Proof of Concept
`poc/forge_config.py` builds the forged file (default `/etc` of the firmware plus `shadow` with a known root password, a new
`.htpasswd`, and a marker) and encrypts it with the firmware key. No secret of the attacker's choosing is needed beyond the key
that ships with the firmware:

```sh
python3 -I poc/forge_config.py --rootfs <rootfs> --out config.bin --unicorn \
    --openssl <cramfs>/openssl --qemu "qemu-arm -L <rootfs> -E LD_LIBRARY_PATH=<cramfs>"
#   config (type c) @0x0d5b54 ... -> 'mu25c89wfvequ19n'      (Unicorn run of sub_68e98: MATCH)
#   [+] config.bin: 18000 bytes, header b'Salted__'
#   [*] device-side decrypt command rc=0, plaintext == archive: True
```

On a device: log in to the web interface (default `insys` / `moros`), open *System → Update*, upload `config.bin` and confirm on
the second page. The confirm page is a plain form POST that carries the update type:

```sh
curl -u insys:moros -d 'type=c' http://<device>/cgi_c_write_image      # md5sum -c ; tar ; rm -Rf /etc_flash/* ; cp -a ...
```

After the next reboot the root password is `pwned` and the web login is `attacker` / `attacker` (values chosen by the script);
`insys` / `moros` is rejected. Not run against real hardware — confirmed in emulation as follows.

## Emulation Verification
**Level 1 — full-system QEMU (`full_system`).** The stock userland was booted with the recipe recorded in `emulation_evidence/`
(Linux 6.1.149 built with OABI compatibility because the firmware targets a non-EABI KS8695 kernel, `qemu-system-arm -M virt`,
RAM MTD partitioned like the device, vendor `/init → startup_moros`). That earlier run only reached `401` on `GET /`; the PoC
steps below were added in `poc/emu/` (the only lab hooks are the RAM flash, seeding the fresh config partition with the firmware's
own `/etc` as `write_default` does, and an observer that prints state on the serial console — `thttpd`, `libmoros.so` and
`/cramfs/openssl` are unmodified):

```sh
python3 -I poc/emu/build_lab.py --zip <Update_*.zip> --kernel <zImage-lab> --busybox <armel busybox> --data <cramfs> --lab <lab>
cp config.bin <lab>/flash/lab/config.bin
python3 -I poc/emu/run_poc_vm.py --lab <lab> --out <run> --config config.bin      # ~1 min, one VM, raw logs in <run>/
```

Observed (`poc/emu/evidence/run5/`, the port is the forwarded LAN address 192.168.1.1:80):
- `GET /cgi_s_index` without credentials → `401 Unauthorized`; with `insys:moros` → `200 OK` (4,839-byte status page).
- In the guest, the firmware's own `/cramfs/openssl bf -d -k mu25c89wfvequ19n` decrypts the forged file (rc=0, `tar` lists
  `etc_flash/...`).
- `POST type=c` to `/cgi_c_write_image` → `200 OK`; `/etc_flash` now contains the attacker's `shadow`
  (`root:$1$3T4u1cnv$...`), `htpasswd_changed` = `attacker:kZJVnhpuTLlls` and the marker file.
- After the boot-time apply step (`cp -a /etc_flash/* /etc/`, `htpasswd_changed → /var/web/.htpasswd`) the stock `thttpd` answers
  `401` for `insys:moros` and `200 OK` for `attacker:attacker`.

![image](image/4_emulation.png)

Not reproduced, stated for accuracy: (1) `cgi_c_update` itself answered `INVALID_IMAGE` to every synthetic multipart body tried
(curl's layout and six hand-built browser-style variants), although it had stored the bytes intact — its type detection
(0x84710-0x85184) was not fully reversed, so the PoC staged `/tmp/update/image` in the guest with the three commands of the `c`
branch (0xb9068, 0xb9088, 0xb9094) and continued through the unmodified `cgi_c_write_image`; (2) the RAM-backed flash did not
retain the partition across the guest reset (cause not analysed), so the post-reboot state was not captured and the apply step
of `startup_moros` was run in the live guest instead.

**Level 2 — qemu-user and Unicorn (`user_mode`).** The vendor routine `sub_68e98` executed under Unicorn yields both keys, the
forged file was encrypted and decrypted with the vendor's `openssl` (OpenSSL 1.1.1q, `/cramfs`) under `qemu-arm`, and the same
binary decrypts the vendor's `Monitoring_2.6.3` package with the ExtApp key into a 191-entry archive:

```sh
qemu-arm -L <rootfs> -E LD_LIBRARY_PATH=<cramfs> <cramfs>/openssl bf -in monitoring.bin -out monitoring.dec -d -k baicew4Esohph8Ve
# monitoring.bin = Monitoring_2.6.3 without its 64-byte uImage header;  rc=0; head: 1f8b 0800 (gzip);
# tar -tzf monitoring.dec: app.bin, app.info, app.init, app_httpd, ... (191 entries)
```

![image](image/5.png)

| Static claim | Dynamic result |
|---|---|
| Hard-coded key at 0xd5b54 decodes to `mu25c89wfvequ19n` | Confirmed: `sub_68e98` under Unicorn; vendor `openssl` decrypts the forged file (qemu-user and in the VM) |
| Second blob 0xd5e8c is the ExtApp key `baicew4Esohph8Ve` | Confirmed: vendor `Monitoring_2.6.3` package decrypts to a valid archive |
| Factory web password is `insys` / `moros` | Confirmed: 401 vs 200 on the stock `thttpd` |
| `cgi_c_write_image` type `c` replaces `/etc_flash` without any authenticity check | Confirmed: `shadow` and `htpasswd_changed` replaced; new web login accepted, old one rejected |
| Upload accepted through `cgi_c_update` over HTTP | Not reproduced (see above); file staged with the CGI's own commands |
| State survives a reboot | Not captured in QEMU; boot-time apply shown in `startup_moros:62,65-66` |

## Verification notes
Everything was re-derived from the ZIP at the SHA-256 above with `poc/unpack.py` (Python standard library: `zipfile`, `gzip`,
`lzma`, a `newc` cpio reader; the data partition with `unsquashfs`) and re-checked in a capstone listing of `lib/libmoros.so`
made with `poc/dis.py`; addresses match the original analysis where it gave them (0x68e98 seed 0x78, 0xb904c, 0xb9068, 0xb9588,
0xb9a74, 0xb9a80). Differences:
- The original report lists both keys under the `config.bin` path. 0xd5b54 / `mu25c89wfvequ19n` is the config key (type `c`,
  0xb9044); 0xd5e8c / `baicew4Esohph8Ve` is used by the type `e` branch (0xb90a4) and opens the vendor's `Monitoring` package —
  which also resolves the report's open point "Monitoring image key not located".
- The original report left the default web password unverified ("no brute force"). An offline DES-crypt comparison of nine obvious
  candidate words (vendor and product names, `admin`, `password`, `1234`) against the hash gives `moros` — no dictionary or
  brute-force attack was run — and the firmware accepts it (the `RSM` variant's `htpasswd_insys_icom` hash was not recovered).
- Not in the original report: the restore also turns the archive's `.htpasswd` into `/etc_flash/htpasswd_changed`, which
  `startup_moros:65-66` installs as the web password.
- `image.md5` is computed twice: the upload helper hashes the raw upload (0x850c0/0x85140), and the `c`/`e` branches overwrite it
  with the MD5 of the decrypted file (0xb9094 / 0xb912c) — the "verification" at 0xb9588 therefore compares the device's own data.

## Impact
An attacker with access to the web interface — which on a factory-default device means anyone who can reach TCP 80/443, since the
default login `insys` / `moros` is valid — gains persistent root on the router (root password of their choice, web password of
their choice, arbitrary daemon/cron/firewall configuration) and persistent access to all traffic and credentials handled by the
device. Integrity and availability of the configuration are fully compromised and the legitimate administrator is locked out.
Scored with `PR:H` because the CGI sits behind the Basic-auth login; with the default password still in place the effective vector
is `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (9.8).

## Suggested Remediation
1. Sign configuration (and firmware) packages with an asymmetric vendor key and verify the signature in `libmoros.so` before
   anything is unpacked or written; remove the hard-coded Blowfish keys (they only obfuscate, and are the same on every device).
2. Do not replace `/etc_flash` wholesale: apply an explicit allow-list of settings, and never take `shadow`, `passwd`, `htpasswd`
   or service-enabling files from an uploaded archive without re-authenticating the current administrator.
3. Force a password change on first login and remove the shared default account `insys` / `moros`.

## References
- Firmware URL: https://public.centerdevice.de/download/6ff602db-d8e8-4b10-b474-90d54b13b703/document/cf3cff1e-b512-dd96-b9da-4fcc118d58ce
- Firmware ID: B06-06
- Affected binary: `lib/libmoros.so` (sha256 `d44ec10157cbccb11bba8d11214d846644e094f3199fe65ef0e1e8393b3874fd`), functions
  `sub_68e98` (0x68e98), `cgi_c_update` (0xb8938), `cgi_c_write_image` (0xb94f0); script `usr/bin/startup_moros`
