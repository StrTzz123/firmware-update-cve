# Netis MW5230 — Firmware update chain flashes attacker-crafted images without any signature check (CWE-494)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 Download of Code Without Integrity Check (primary); CWE-345 Insufficient Verification of Data Authenticity; CWE-319 Cleartext Transmission of Information |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (attacker models in Impact) |
| Affected firmware | netis(MW5230_EU)-V2.2.39550.bin (V2.2.39550, built 2016-07-01) |
| SHA-256 | 645e08b908d95df8771fcfef127065ba45c6d2e7d17e6fa0d1fb47071f574b2b |
| Vendor | Netis (Netcore/Realtek SDK: `TYPE_MSG_OF_ROUTER_PRODUCT=netis-MW5230`, boa `ServerName netcore`) |
| Firmware ID | B13-29 |
| Report date | 2026-12-28 |

## Summary

Every firmware update entry point of the Netis MW5230 (web upload, URL/TFTP/FTP upgrade tools, TR-069 download) copies the
image to `/tmp/upload_file`, runs `bin/checkupfile` and then `bin/update_main`, which erases and writes the kernel and
rootfs partitions and reboots. The only gates before the write are a 4-character block magic, a length/UUID structure
walk and a keyless additive checksum — no cryptographic signature, MAC or vendor public key is involved anywhere on this
path, and the boot loader does not verify anything either. An image whose SquashFS was replaced by the attacker (backdoor
added to the boot script) and whose only "fix-up" was a 16-bit sum therefore passes the vendor verifier and is flashed.
This was confirmed in a full-system QEMU emulation of the vendor userland: `checkupfile` returned 0 for the crafted
image (and for three variants with one payload byte flipped), an **unauthenticated** `POST` to
`/cgi-bin-igd/put_file.cgi` was processed by boa/`cgitest.cgi`, and `update_main` erased and wrote the crafted blocks
("wrote success", then reboot).

## Vulnerability Details

### 1. Image format and update chain

- Image = chain of blocks, each `magic[4] | addr[4] | field[4] | len[4] | payload[len]`:
  `cr6c` kernel block at 0x0 (`len=0x15fc42`, loader + LZMA kernel) and `r6cr` root block at 0x15fc52
  (`len=0x87f042`: SquashFS 4.0 at 0x15fc62 + 17134-byte trailer holding `VersionUUID2;NetcoreAR4A4` and the factory
  arguments, e.g. `VERSION_MSG_OF_ROUTER_PRODUCT=netis(MW5230_EU) 2.2`).
- All entry points converge on the same pair of programs:
  - `web/cgi-bin/cgitest.cgi` (= `bin/cgitest.cgi`, sha256 5a2b4805…): form `put_file` (file offset 0x5a8c) →
    `/tmp/upload_file` → `execle("/tmp/checkupfile", …)` (0x5bec/0x5c00) → `/tmp/update_main %s %s` (0x5f58/0x5f40);
    failure paths only write `/tmp/upgrade_error` / `/tmp/upstatus`.
  - `bin/url_upgrade`: `"GET /%s HTTP/1.1"` (0x4c0c, plain HTTP), `"/tmp/checkupfile %d %d %s"` (0x49a0),
    `"/tmp/update_main"` (0x4a2c); `bin/tftp_upgrade`: `"/usr/bin/tftp %s %s -g -r %s -l /tmp/upload_file"` (0x273c) →
    `"/tmp/checkupfile %d %d"` (0x2528) → `"/tmp/update_main %ld %ld"` (0x25f8); `bin/ftp_upgrade`:
    `"/usr/bin/ftpget -u %s -p %s -P %s %s /tmp/upload_file %s "` (0x270c) → same pair.
  - `bin/cwmpClient` (TR-069): `cp %s /tmp/upload_file` → `/bin/checkupfile` → `/tmp/update_main 0 %d` (static only).
  - `bin/auto_update.sh:3` `cmd="url_upgrade http://192.168.100.100"`, started at boot (`:6-7`) and daily at 05:00
    (`:15-16`) — but the default boot does not start it (see Emulation).

### 2. `bin/checkupfile` — no signature check

The block walk compares the header against the four magic strings `cs6c`/`cr6c`/`w6bg`/`r6cr` and feeds each payload to
an additive sum (`0x400ba0`: sum of big-endian 16-bit words, `0x400b10`: sum of bytes) that only has to be zero. The
strings `swversion`, `AR4A4`, `Netcore` and `CHECK_UUID_FILE=%d` are plain-text comparisons. No hash, HMAC or RSA code
exists in the binary. (In the emulation even single-byte-modified payloads passed, see below.)

![image](image/1.png)

### 3. `bin/update_main` — erase and write whatever has a known magic

`update_main` maps the same file, selects the target by magic (`cs6c`, `cr6c`, `w6bp`, `r6cr`, `boot`, `ALL1`, `ALL2`
"Total Image (no check)"), opens `/dev/mtdc1` / `/dev/mtdc2`, calls the MTD erase ioctl and writes the payload.

![image](image/2.png)

### 4. Nothing cryptographic on the path

```
$ for f in bin/checkupfile bin/update_main bin/url_upgrade bin/tftp_upgrade bin/ftp_upgrade web/cgi-bin/cgitest.cgi bin/cwmpClient; do
    printf '%-26s ' "$f:"; readelf -d $f | grep NEEDED | sed 's/.*Shared library: \[\(.*\)\]/\1/' | tr '\n' ' '; echo; done
bin/checkupfile:           libc.so.0 libgcc_s.so.1
bin/update_main:           libc.so.0 libgcc_s.so.1
bin/url_upgrade:           libc.so.0 libgcc_s.so.1
bin/tftp_upgrade:          libc.so.0 libgcc_s.so.1
bin/ftp_upgrade:           libc.so.0 libgcc_s.so.1
web/cgi-bin/cgitest.cgi:   librsa.so libc.so.0 libgcc_s.so.1
bin/cwmpClient:            libcrypt.so.0 libpthread.so.0 libc.so.0 libgcc_s.so.1
```

`librsa.so` (`netcore_rsa_verify`, hard-coded `PUBKEY360`) is only consulted to decide whether an upload is a signed
vendor plug-in (`igdmptd`) that should be executed directly; when that RSA check fails the CGI simply continues with the
unsigned firmware path — the emulation shows exactly this ("I's not igdmptd,check /tmp/igdmptd rsa occured!").

## Proof of Concept

`poc/build_evil_image.py` needs no key or secret:

1. `unsquashfs -o 1440866 netis\(MW5230_EU\)-V2.2.39550.bin` → `rootfs/`.
2. Prepend two lines to the boot script `etc/profile` (run by the vendor init as root): write `/tmp/pwned` and print
   `B13-29-PWNED …` on the console.
3. `mksquashfs rootfs evil.sqfs -comp gzip -b 131072 -all-root -no-xattrs -noappend -no-exports`.
4. Keep the vendor trailer, put the new length (8909550) in the `r6cr` header and set the last two bytes so that the
   big-endian 16-bit word sum of the payload is 0 → `evil.bin` (10350416 bytes, sha256
   4083725040faa6c30cc387edcb1954aed49558785297eb5fbf404d1d9f5fd673).

Deliver it the way the web UI does (the device's own form posts to `/cgi-bin-igd/put_file.cgi`, field `put_file`):

```
curl -http1.1 -H 'Host: 192.168.1.1' -F 'put_file=@evil.bin;filename=evil.bin' \
     http://192.168.1.1/cgi-bin-igd/put_file.cgi        # no credentials sent
```

or offer it over HTTP/TFTP/FTP to a device that runs `url_upgrade`/`tftp_upgrade`/`ftp_upgrade`.

## Emulation Verification

Level: **full-system QEMU** (`qemu-system-mips -M malta -cpu 24Kf -m 256`, Debian `vmlinux-4.19.0-21-4kc-malta`), arch
`mipseb` (MIPS32 BE, uClibc 0.9.30.3). The vendor SquashFS is unpacked into an initramfs; a helper BusyBox prepares
proc/devtmpfs/sysfs, a pcnet NIC, the bridge modules and a 16 MiB RAM-backed MTD device (`mtdram`, preloaded with the
vendor image = "the running firmware"), then `exec /sbin/init` hands PID 1 to the vendor init, which runs the untouched
vendor `/etc/profile` (boa, dnrd, udhcpd, miniigd, …). Console excerpts of both runs are kept in `poc/logs/`.

```
bash poc/emu/prepare.sh "<netis(MW5230_EU)-V2.2.39550.bin>"   # unpack + build evil.bin + helper packages into _work/
python3 -I poc/emu/run_vm.py vendor                            # vendor firmware: PoC below (≈2 min)
python3 -I poc/emu/run_vm.py evil                              # boots the crafted image's rootfs (≈1.5 min)
```

Observed on the serial console of the emulated router (vendor binaries, sha256 printed in the guest, equal to the ones
extracted from the firmware image on the host):

1. `sh /lab/poc1.sh`: vendor `/tmp/checkupfile 0 <len>` returns **rc=0 for the original image and rc=0 for the crafted
   image** (`len=10350416;stHeader->len=8909550`); `/tmp/upload_file` is byte-identical to `evil.bin`.
   ![image](image/3_emulation.png)
2. `POST` of `evil.bin` (multipart, field `put_file`, **no `Authorization` header**): boa logs `content_length:10350576`,
   `cgitest.cgi` logs `put_file=134,10350416`, computes the MD5, fails the RSA plug-in check
   (`I's not igdmptd…`), runs `checkupfile 134 10350416` (accepted) and `update_main 134 10350416`, which reports
   `burn Addr= 0x30000` / `Open device:/dev/mtdc1` / `erase device /dev/mtdc1 from 30000 to 18fc52` /
   `write 1440850 to flash` / `wrote success`, then `burn Addr= 0x1a0000` / `pHeader->signature: hsqs` /
   `Open device: /dev/mtdc2` / `erase device /dev/mtdc2 from 0 to 87f2ee` / `write 8909550 to flash` /
   `wrote success` / `Kill_flag: 1`, followed by `reboot: Restarting system`.
   ![image](image/4_emulation.png)
3. Booting the rootfs extracted from `evil.bin` (what the device boots after that reboot): the console shows
   `B13-29-PWNED attacker code ran as root at boot (/etc/profile)`, `/tmp/pwned` exists, boa serves the UI.
   4. Negative controls in the same guest: three variants of `evil.bin` with **one** payload byte flipped each (kernel payload
   offset 0x2918, rootfs payload offsets 0x15fc62 and 0x17fc62) were also accepted by the vendor `checkupfile` with rc=0 and
   no `CheckSUM error` / `fmCheck Error` message — the additive-checksum routines present in the binary did not reject these
   changes; the gates actually seen are the block magic and the length/UUID structure.
   ![image](image/5_emulation.png)

| Static conclusion | Emulation |
|---|---|
| `checkupfile` checks only magic/length/UUID/checksum, no signature | confirmed: crafted image (replaced SquashFS) accepted, rc=0 |
| `cgitest.cgi` RSA gate only protects the `igdmptd` plug-in path | confirmed: RSA mismatch message, then firmware path |
| `update_main` erases and writes by magic without verifying content | confirmed: both crafted blocks written to the MTD device, then reboot |
| Web upload needs the admin account | **not observed**: factory-default boa processed the upload without credentials (`/tmp/passwd` is `:`) |
| `auto_update.sh` pulls `http://192.168.100.100` daily | script present, but 0 `auto_update.sh`/`url_upgrade` processes after the default boot |

Not verified: the bytes of the emulated flash after the reboot (the `mtdram` pages are vmalloc'ed, and the Debian Malta
kernel stops after "User-defined physical RAM map" when `mem=` is used to reserve a contiguous range for `phram`), the
vendor kernel/boot loader, and the download tools (`url_upgrade`, TFTP, FTP, TR-069) were not driven — their behaviour
rests on the strings above.

## Impact

An attacker on the LAN side (or anyone who can answer the device's plaintext firmware download) replaces kernel and
rootfs with arbitrary code that runs as root after the next reboot: backdoors, credential capture, traffic
manipulation, or a bricked router. No secret is needed: the "checksum" is a 16-bit sum. The CVSS vector reflects the
unauthenticated web upload seen in the factory-default configuration; for an attacker who has to intercept an
admin-triggered download instead the vector would be `AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (7.1), and with stolen admin
credentials `AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (6.8).

## Suggested Remediation

1. Sign firmware images (e.g. Ed25519/RSA-3072 over a digest of all blocks, signature appended in a TLV) and verify the
   signature in `update_main` against a public key stored in the boot loader **before** any erase; keep the loader's
   check so that only signed kernel/rootfs partitions are booted (secure boot chain).
2. Reject unsigned images in every entry point (`cgitest.cgi`, `url_upgrade`, `tftp_upgrade`, `ftp_upgrade`,
   `cwmpClient`) and require an authenticated session with a CSRF token for the web upload; do not ship an empty
   administrator account.
3. Fetch updates only over TLS with certificate validation (CWE-319) and bind the update to the device model/hardware
   ID.

## References

- Firmware URL: ftp://ftp.ufanet.ru/pub/firmware/Netis/MW5230/netis(MW5230_EU)-V2.2.39550.bin
- Firmware ID: B13-29
- Evidence: `image/`, `poc/` (image builder, emulation driver, guest scripts), `emulation_evidence/` (earlier
  boot-only evidence run by another agent: vendor init completes and boa serves the original pages).

## Verification notes

- Re-verified against the firmware file: SquashFS at 0x15FC62, block headers, `checkupfile`/`update_main` strings and
  code at the file offsets shown in the screenshots (non-PIE, file offset = vaddr − 0x400000; the addresses quoted in
  `analysis_batch_13/runs/B13-29/report.md` match), DT_NEEDED lists, `auto_update.sh`, the web form in `web/update.htm`.
- Corrections / additions to the original report: (1) `cr6c` is handled by `update_main` with **two** writes — the
  kernel part through `/dev/mtdc1` at 0x30000 and the SquashFS through `/dev/mtdc2` at 0x1a0000 (the report only lists
  the two devices); (2) `auto_update.sh` is not started by the default boot in emulation, so the "daily pull" is only a
  potential path; (3) no `swversion` comparison was printed by `checkupfile` in the emulation, i.e. the downgrade check
  was not exercised for this image; (4) in the factory-default emulation boa accepted the firmware upload without any
  credentials; (5) (5) the report lists a per-block additive
  CheckSUM as an enforced check; the routines exist (0x400b10 / 0x400ba0), but in emulation `checkupfile` returned 0 for
  three single-byte-modified payloads (kernel and rootfs block) without any checksum message, so it was not effectively
  enforced for these cases (reason not determined) — the crafted image does not even depend on a correct checksum.
- Emulation deviations from a real device: Debian 4.19 Malta kernel instead of the vendor kernel; RAM-backed MTD device
  with `/dev/mtdblock1`, `/dev/mtdc1`, `/dev/mtdc2` as aliases of one device; vendor AP-MIB storage `/dev/mtd` is a RAM
  file (as in `emulation_evidence/`); no wireless/GPIO hardware.
