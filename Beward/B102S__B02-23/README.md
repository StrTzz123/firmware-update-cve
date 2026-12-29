# Beward B102S — Firmware update packages (`.udx`) are never authenticated: a forged package is applied and executes as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-354 (Improper Validation of Integrity Check Value) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW_BEWARD_3.1.0.0.3.18.zip` (B102S IP camera, version 3.1.0.0.3.18 "lite"; Hi3518 SoC, Linux 3.0.8, ARMv5TE little-endian, uClibc) |
| SHA-256 | `9d16e71bf42f5dcc29e6cf88e2b2d1d0eace773a50acc4ed66b762adaf0ac715` |
| Vendor | Beward |
| Firmware ID | B02-23 |
| Report date | 2026-12-29 |

## Summary

The Beward B102S camera is updated with two proprietary `.udx` archives (kernel, `/bin/busybox`, init scripts, the main
application). They are applied by the main application `ix3000`, which also embeds the GoAhead-based web server. Before a
package is applied, `SS_NETMAIN_UpdateFile` only compares four magic words, two flag bits and the declared file length;
no digest and no signature is ever computed, and `ix3000` imports no verification-capable crypto function at all. An
attacker who can reach the upload CGI with Administrator credentials — also the factory default `admin`/`admin` in this
firmware — can therefore flash an arbitrary kernel and root file system, overwrite any file, or run an arbitrary script
as root. This was confirmed dynamically: the unmodified vendor `ix3000`, `device_service`, `busybox` and `rcS` were
booted in full-system QEMU and applied a forged 1,378-byte package, executing its `run_once.sh` record with uid 0.

## Vulnerability Details

**Where.** `ix3000` (record `/usr/ix3000.tar` → member `ix3000`, ARM ELF, stripped, 3,544,148 bytes, sha256
`59d101d7d3405363469fb15c07228c4a1b0deca342f04c4fa9bcddfd887f2d2c`). Virtual address = file offset + 0x8000.
Function names are the vendor's own log strings (`SS_NETMAIN_*`); the binary itself is stripped.

**Entry points (all end in `SS_NETMAIN_UpdateFile`, VA `0x3addc`, type `0x10` = `.udx`):**

| Entry | Evidence | Authorisation |
|---|---|---|
| `POST /cgi-bin/upgrade_cgi` | CGI table entry `{handler = 0x2f650, name = "upgrade_cgi"}` at VA `0x2235c`; handler calls `0x3addc` at `0x2f8cc` | `userLevel == 2` (Administrator) required, `0x2f690`–`0x2f698`; user and password are read from the query string (`?user=..&pwd=..`), exactly as the vendor page `en/sysupgrade.asp` line 58 sends them |
| `https_cgi` (certificate uploads) | `{handler = 0x27c7c, name = "https_cgi"}` at `0x223e4`; `bl 0x3addc` at `0x281a4` | `userLevel == 2` at `0x27ca0`–`0x27ca4` |
| ONVIF `tds:StartFirmwareUpgrade` (`device_service`, TCP 2000) | string `http://%s:%d/cgi-bin/upgrade_cgi`; the daemon has no `.udx` parser (no `0x12345678`, no `udx` string) | forwards to the CGI above (static evidence only, not exercised) |

**The complete validation of a firmware package** is the block at VA `0x3af90`–`0x3b0c4` (image 1):

1. length > 0x40;
2. last 64 bytes (trailer): `trailer[0] == 0x12345678` and `trailer[0x3c] == trailer[0]` (`0x3b028`–`0x3b040`);
3. header: `hdr[0] == 0x12345678` and `hdr[0x3c] == hdr[0]` (`0x3b058`–`0x3b06c`);
4. model flag `hdr[0x0c] & 0x20`, where the model function at `0x6286c` is `mov r0,#0x20 ; bx lr` (`0x3b070`–`0x3b078`);
5. flag bits `hdr[0x08] & 3` (`0x3b07c`–`0x3b084`);
6. received length == `hdr[0x14]`, otherwise only the log line `file length not match .........` (`0x3b088`–`0x3b090`);
7. `Ready SS_NETMAIN_Update_PathFileEx` → `bl 0x3aad0` (`0x3b0a4`–`0x3b0bc`).

There is no digest, MAC or signature in this list and no key material in the binary: none of the 466 imported functions can
verify a signature; the only crypto imports are `SHA1_*`, `RC4*`, `RSA_generate_key`, `EVP_Encode*` (Base64) and `BIO_*`
(image 3). The flash writers add nothing: `SS_MTD_WriteLinuxKernel` (`0x5c270`) rejects only `size > 0x280000`, then opens
`/dev/mtd0`, erases 0–0x300000 in 0x80000-byte `ioctl(MEMERASE)` blocks and calls `write` with the record bytes unchanged;
`SS_NETMAIN_WriteFileToFlash` (`0x3a52c`) is `fopen("<path>.upd", "w+b")`. Neither calls a checksum or hash function.

Two paths even rewrite the model flag before it is tested: when the first record path contains `en.tar`
(`0x3afd0`–`0x3afe4`), or when the file name contains `.lang` and `hdr[0x1b] == 1` (`0x3afec`–`0x3b010`), the code
stores 0x20 into `hdr[0x0c]` itself.

![image](image/1.png)

**What a record becomes.** `SS_NETMAIN_Update_PathFileEx` (`0x3aad0`) iterates the `hdr[0x10]` records of 256 bytes
(`path[128]`, `size`, `offset`, `mode`), sleeping 10 ms between records:

| Record path | Handling | Destination |
|---|---|---|
| contains `ix3000-bak` or `S10mpp` | skipped (`update file skip`) | — |
| contains `ix3000.tar` | `0x3a83c` | replaces the main application |
| contains `en.tar` | `0x3a994` | extracted into the web root |
| contains `uImage` | `0x3a1b0` → `SS_MTD_WriteLinuxKernel` | **`/dev/mtd0` (kernel partition)** |
| contains `rootfs.part` | `0x3a010` → `SS_MTD_WriteRootfs` | **`/dev/mtd1` (rootfs partition)** |
| `run_once.sh` | `SS_NETMAIN_WriteFileToFlash("/tmp/run_once.sh")`, then `system("chmod a+x %s;sh %s &")` at `0x3acf0` | **arbitrary commands as root** |
| any other absolute path | `SS_NETMAIN_WriteFileToFlash(path, data, size)` at `0x3ad04` | **arbitrary file overwrite** |

The vendor packages use the last row themselves to replace `/bin/busybox`, `/etc/init.d/rcS` and `/usr/ix3000.tar`.

![image](image/2.png)

The vendor package header shows what the format offers to a validator — magic, version, flags, model mask, record count,
length, part index — and none of it is a cryptographic value:

![image](image/3.png)

## Proof of Concept

`poc/forge_udx.py` (standard library only) builds the package; no key, secret or vendor tool is needed.
`poc/payload/run_once.sh` records its uid into `/tmp/b02_23_poc_marker` and echoes the same text to the daemon's stdout.

```sh
cd ~/FirmwareUpdateAudit/cve_reports/Beward/B102S__B02-23
python3 poc/unpack_udx.py ~/FirmwareUpdateAudit/downloads/batch_02/beward/FW_BEWARD_3.1.0.0.3.18.zip _work/unpacked
python3 poc/forge_udx.py build --out _work/poc.udx \
    --record "/tmp/b02_23_written_by_udx=poc/payload/note.txt" --record "run_once.sh=poc/payload/run_once.sh"
python3 poc/forge_udx.py check _work/poc.udx            # replay of the device-side checks: ACCEPT (1378 bytes)
# against a lab camera; Administrator credentials in the query string, as the vendor page sends them:
curl -s -F 'poc.udx=@_work/poc.udx;type=application/octet-stream' \
     'http://<camera>/cgi-bin/upgrade_cgi?user=admin&pwd=<admin-password>&0.9133704'
```

Expected device answer: `OK` / `Filename = poc.udx` / `Size = 1378 bytes`; afterwards `/tmp/run_once.sh` has run as root
and `/tmp/b02_23_written_by_udx`, `/tmp/b02_23_poc_marker` exist. A record named `uImage*` would additionally be written
unchanged to the kernel partition.

## Emulation Verification

**Level: full-system QEMU (level 1), status confirmed.** The unmodified vendor update files were packed as the initramfs
and booted on `qemu-system-arm 10.2.1 -M virt -cpu cortex-a15 -accel tcg -m 256M -smp 1` with the Debian
`vmlinuz-6.1.0-50-armmp` kernel (the Hi3518 vendor kernel has no QEMU machine model). Vendor BusyBox 1.23.1 is PID 1, the
unmodified `rcS` runs, and a lab stand-in for the missing `/usr/run` launcher starts `/myapp/ix3000`. The md5 values printed
inside the guest (`ix3000 78a0e1cf…`, `device_service 859e2349…`, `busybox 68322538…`, `rcS 0022de74…`) equal the values
of the records extracted from the vendor package.

```sh
cd ~/FirmwareUpdateAudit/cve_reports/Beward/B102S__B02-23
bash poc/emu/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_02/beward/FW_BEWARD_3.1.0.0.3.18.zip _work emulation_evidence/report_run
bash poc/make_evidence.sh _work/unpacked _work/unpacked/zip      # static evidence -> poc/evidence/
python3 poc/make_shots.py                                          # screenshots from the evidence files
```

`reproduce.sh` unpacks the ZIP, fetches 7 pinned runtime packages, builds the initramfs, forges the two packages, boots
one VM (web server reachable after 29 s, `GET /` → 302, `GET /login.asp` → 200) and drives the live CGI through
`hostfwd 127.0.0.1:58379 → 192.168.0.99:80`. Raw logs: `emulation_evidence/report_run/` (`probes.txt`, `console.log`,
`application.log`, `qemu.log`, `summary.json`). The earlier Codex run (`emulation_evidence/README_run.md`) supplied the
boot recipe but only issued read-only GETs: no login and no upload.

| Step (live vendor `ix3000`) | Request | Observed |
|---|---|---|
| Unauthenticated upload | `POST /cgi-bin/upgrade_cgi` (multipart, `poc.udx`) | `HTTP/1.1 401 Unauthorized`; daemon log `invalid auth '' ''` |
| Administrator with empty password | `GET /cgi-bin/upgrade_cgi?user=admin&pwd=` | `401`; log `invalid auth 'admin' ''` |
| Factory default found | `…?user=admin&pwd=admin` | `200`; log `userLevel = 2` |
| Negative control, same records, `hdr[0x14]=99999` | `POST …upgrade_cgi?user=admin&pwd=admin…` | `Request failed: The upgrade file is not correct!`; log `file length not match .........` |
| **PoC, forged `poc.udx` (1378 bytes, sha256 `4d2b8fc7…35f762`)** | same POST | **`OK` / `Filename = poc.udx` / `Size = 1378 bytes`**; log `Ready SS_NETMAIN_Update_PathFileEx` … `UPDATE PathFileEx DONE!` |

![image](image/4_emulation.png)

Inside the guest afterwards: `/tmp/run_once.sh` (648 bytes, md5 equal to the payload built on the host), the overwritten
file and the marker `Uid: 0 0 0 0 uid=0 gid=0`; the same marker lines appear on the daemon's stdout because `system()`
children inherit it.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| CGI needs `userLevel == 2` | 401 without or with wrong credentials, 200 with `admin`/`admin` |
| Only the length test rejects malformed packages | wrong `hdr[0x14]` → rejected; everything else accepted |
| No authenticity check before `PathFileEx` | forged package applied, `run_once.sh` executed as root |
| `WriteFileToFlash` writes arbitrary paths | `/tmp/b02_23_written_by_udx` created with attacker content |

Not covered by the emulation: the kernel (`/dev/mtd0`) and rootfs (`/dev/mtd1`) record types (no flash in the VM), the
`https_cgi` and ONVIF entries, a reboot / persistence check, and the real Hi3518 kernel. `/config` is an empty tmpfs, so the
device ran with its built-in default configuration (hence `admin`/`admin`); the vendor login script still carries the
commented line `/*$("password").value = "admin";*/` (`en/jsmain/index.js` line 63). Lab additions are limited to uClibc
libraries, a static BusyBox for helpers, `/bin/sh`, `/etc/inittab`, the `/usr/run` launcher and a logging `reboot` shim;
the guest is reachable only from 127.0.0.1 and the VM was powered off afterwards (`reboot: Power down`, `qemu rc=0`).

## Verification notes

Everything below was re-derived from the ZIP with `poc/*.py`; text evidence is in `poc/evidence/`.

* Confirmed as stated in the original report: the checks at `0x3b014`–`0x3b090`, the dispatch strings and `system()` call
  in `PathFileEx`, the kernel writer guard (`cmp r2, #0x280000`), zero verify-capable imports of `ix3000`, and that the
  vendor packages overwrite `/bin/busybox`, `/etc/init.d/rcS` and `/usr/ix3000.tar`.
* **Correction 1 — the "512 extra bytes" finding (original issue #4) is wrong.** `0x34aa36` is 3,451,446, exactly the
  length of `part1`; both vendor packages have `hdr[0x14] == file length` and a valid 64-byte trailer. Nothing is appended.
* **Correction 2 — CGI table.** The original report lists `upgrade_cgi → 0x2f110` as a dispatcher. The table at `0x22300`+
  is an array of `{handler, name}`; `upgrade_cgi` maps directly to `0x2f650` (entry `0x2235c`), and `0x2f110` is the
  handler of `ptpositionset_cgi`. `https_cgi → 0x27c7c` (entry `0x223e4`) is correct.
* **Correction 3 — `device_service`.** `EVP_VerifyFinal` (PLT `0x9778`) is not a dead import: it is called at `0x2ac670`
  inside gSOAP's generic digest helper (`soap_smd_final() failed`). It is not used for firmware: the daemon has no `.udx`
  parser and only forwards the upload to `upgrade_cgi`. Whether that forwarded request carries credentials was not determined.
* **Addition.** The two model-flag rewrite paths (`0x3afd0`–`0x3b010`) are not mentioned in the original report.
* Function names come from log strings; libc names come from resolving the PLT stubs through `.rel.plt` (`poc/elf_plt.py`).

## Impact

An attacker with Administrator access to the web interface — a default-credential device out of the box, a phished admin,
or anyone who obtains the password that the interface sends in every request URL — gains persistent, full control of the
camera: arbitrary code as root at the next boot, replacement of `/bin/busybox`, the init scripts, the main application,
the kernel and the root file system. Because nothing ties a package to a model or a version, an older or third-party
build can be installed as well (no anti-rollback). The camera can then become a foothold on the video network.

## Suggested Remediation

1. Sign every update package (e.g. Ed25519 or RSA-3072/PSS over a manifest listing each record's path and SHA-256) and
   verify it with a public key stored outside the updatable partitions before any record is touched; reject unsigned
   packages and remove the `run_once.sh` execution path.
2. Restrict record paths to an allow-list, bind the signature to the hardware model and a minimum firmware version, and
   verify the written image after flashing (dual-bank with rollback).
3. Require a non-default Administrator password at first setup and stop sending credentials in the query string.

## References

- Firmware URL: https://data.nag.wiki/Beward/B102S/fw/FW_BEWARD_3.1.0.0.3.18.zip
- Firmware ID: B02-23 (`_queue/B02-23.json`; analysis `state/batch_02_reports/B02-23/report.md`, verdict `NO_VERIFY`)
- CWE-347: https://cwe.mitre.org/data/definitions/347.html
- PoC and evidence: `poc/` (see `poc/README.md`); raw emulation logs: `emulation_evidence/report_run/`
