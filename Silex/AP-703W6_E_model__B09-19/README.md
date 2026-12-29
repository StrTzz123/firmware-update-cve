# Silex AP-703W6 E model — firmware images are never authenticated (16-bit additive checksum only) and the updater accepts the empty default admin password

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345: Insufficient Verification of Data Authenticity (secondary: CWE-1391: Use of Weak Credentials) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (factory defaults; see Impact for a device whose admin password was changed: 7.6 with `PR:H`) |
| Affected firmware | `ap703w6_em_2_2_0.zip` → `AP-703W6_Em.bin` (AP-703W6 E model, version 2.2.0, internal model `SX-ND-7350W6`, OpenWrt Chaos Calmer 15.05.1 / ipq807x, aarch64) |
| SHA-256 | `665523080628741e18a0cf12faf478812b965c6aefc0c4b5a2a3af85d2758b5d` (zip); `03779edf759a6c3dc758bdb74454312bf5d62a69680353975e420432da4361ad` (AP-703W6_Em.bin) |
| Vendor | Silex Technology, Inc. |
| Firmware ID | B09-19 |
| Report date | 2026-12-29 |

## CVE Submission Summary
Silex AP-703W6 E model firmware 2.2.0 authenticates update images only with a 4-byte magic, a model string, and a 16-bit additive checksum over fixed-XOR-obfuscated data, with no cryptographic signature or MAC anywhere in the update chain. Because the shipped web management interface allows login with an empty default admin password over HTTP, a network attacker can upload a forged image and have the device stage and attempt to flash attacker-controlled partitions, including the bootloader. Emulation confirmed that the unmodified vendor web and CLI parsers accept and stage a forged image while rejecting a corrupted-checksum control.
- **Affected Product & Firmware:** Silex AP-703W6 E model (`SX-ND-7350W6`), firmware 2.2.0 (`AP-703W6_Em.bin` in `ap703w6_em_2_2_0.zip`)
- **Vulnerability Type & CWE:** CWE-345 (Insufficient Verification of Data Authenticity); secondary CWE-1391 (Use of Weak Credentials); CVSS 3.1 9.8
- **Vulnerable Component / Function:** `libsxsys.so.2.0` `firm_check_head` (`0xe020`) and `firm_parse_data` (`0xe3b0`), reached via `/usr/sbin/sxcgi`, `/usr/sbin/sxfirmparse`, and `/etc/init.d/firmware`
- **Attack Vector & Preconditions:** Remote HTTP upload to `POST /private/mainte/upload_main.htm` with the factory-default empty admin password (or a compromised cloud update server when cloud update is enabled)
- **Confirmed Impact:** Unauthenticated installation of forged firmware and bootloader (`0:APPSBL`) content, enabling persistent compromise, credential/PSK theft, traffic redirection, or device bricking

## Summary
The update image of the Silex AP-703W6 E model is a vendor-specific "`.VUP`" container that is
accepted by the device after only three checks: a 4-byte magic, the model string, and a 16-bit
additive checksum per strip. There is no signature, no MAC and no hash of the payload anywhere in
the chain (web upload via `/usr/sbin/sxcgi`, cloud/CLI update via `/usr/sbin/sxfirmparse`, flashing
in `/etc/init.d/firmware`), and the payload is only XOR-obfuscated with a fixed 8-byte table.
An attacker who can reach an update entry point can therefore install arbitrary content — including
the bootloader partition `0:APPSBL`. In the shipped configuration the web update page is protected
by a password that is empty by default, and HTTP is enabled on the wired and the wireless side, so
the entry point is reachable without any credential. A forged image (bootloader banner replaced,
version changed, checksum recomputed) was accepted by the vendor updater in an emulated device.

## Vulnerability Details
**Container.** `AP-703W6_Em.bin` (31,440,373 B): `0x00 ".VUP"`, `0x04 u16be 0x0043` (header size),
`0x06 u16be 0x000C` + model string `SX-ND-7350W6` at `0x08`, `0x14 u16be 0x0005` + version `2.2.0`
at `0x16`, `0x1B 0x02` (not compared by `sxfirmparse`), `0x3B u32be` payload length `0x01DFBDB0`,
`0x3F u32be` strip count `0x0000F9A2` (63,906 incl. the empty anchor strip at `0x43`). From `0x4F`
each strip is `[u16be type=3][u16be seq][u32be flash addr][u16be len<=480][data][u16be sum16]`;
`sum16 = sum(data) & 0xFFFF` over the obfuscated bytes, `plain[i] = data[i] ^ K[(seq-1) & 7]`
with the fixed table `K = c3 f3 bc 8a cc e5 d7 9f` stored in `libsxsys.so.2.0`. The strips rebuild
three flash extents: `0:APPSBL` (U-Boot ELF, `0x2A0000`, 526,860 B), the UBI area at `0x800000`
(kernel + SquashFS rootfs, 27,656,192 B) and `0:WIFIFW` (`0x3C00000`, 2,490,368 B).

**The only checks — `libsxsys.so.2.0` (sha256 `dd8a5043…f92e`).** `sxfirmparse` and `sxcgi` import
`firm_check_head` / `firm_parse_head` / `firm_parse_data` from it. `firm_check_head` (`0xe020`)
does `memcmp(buf, ".VUP", 4)` and compares the header model string with two slots of
`/etc/sysconfig/system.dat` — nothing else. `firm_parse_data` (`0xe3b0`) walks the strips: sequence
continuity, the 16-bit additive sum, fixed-XOR decoding, then `open`/`lseek`/`write` of the very
same buffer into `/tmp/firmware/_<partition>` (renamed to the final name after the last strip):

![image](image/1.png)

There is no cryptographic code in the chain: the 119 PLT slots of `libsxsys.so.2.0` are libc
functions and the vendor's own `ctx*`/`sxsysc_*` helpers; `sxfirmparse`, `sxcgi`, `libsxsys.so`,
`libsx.so` import no RSA/ECDSA/hash/digest symbol and link only `libc`/`libgcc`. `sxcgi` contains a
second copy of the same parser (strings `Extension:%c%c%c%c`, `Machine type %s`, `Version %s`,
`Recv data brocken`, ` Address error: %x`, `%s/_%s`) and only adds progress messages.

![image](image/5.png)

**Flashing without a second look.** After an upload the device reboots; `/etc/init.d/firmware`
`stop()` (`K80firmware`) runs `do_upgrade` for `FIRM_LIST="0:APPSBL rootfs 0:WIFIFW"`: the staged
file is classified by its first 4 bytes only (`7f454c46`/`55424923`/`68737173`) and written with
`dd | mtd write` or `ubiformat -y -f`. A/B switching of `primaryboot` is a fail-safe, not an
integrity check. U-Boot contains QCA's secure-boot scaffolding (`do_boot_signedimg`,
`secure_authenticate`, `secure boot fuse is enabled / not enabled`), but the vendor image itself
carries no signature: either the fuse is not blown or the vendor's own image could not boot. The
fuse state is a hardware property that cannot be read from the image.

**Entry points.**
1. Web UI — `POST /private/mainte/upload_main.htm` (multipart field `fileupload`) handled by
   `sxcgi` + lighttpd 1.4.54. The page needs a login, but `ROOT_PASSWORD=` is empty in the shipped
   configuration, and `root` has no password either:

   ![image](image/2.png)
2. Cloud update — `sxcloudctrl` runs `/usr/sbin/self_firmup.sh <url>` for a `Firmware` job; it
   downloads with `curl -k` (lines 63/66, TLS certificate validation disabled) and runs
   `sxfirmparse -f ${OUTPUT} -c "parse"` (line 83) behind a `# TODO : Compare firmware info`
   (line 82). `CLOUD_ENABLE=DISABLE` by default mitigates this path.
3. No version, anti-rollback or hardware binding beyond the model string: the header version is
   printed, never compared.

## Proof of Concept
`poc/forge_vup.py` turns the vendor image into an attacker image without any key: it changes the
header version `2.2.0` → `9.9.9`, replaces the U-Boot banner inside the `0:APPSBL` extent with
`U-Boot B09-19 POC: bootloader modified by forge_vup.py`, and recomputes the one affected strip
checksum. Result: 50 bytes differ from the vendor file, `forged.bin` sha256
`313ae100e3088b21bceb1bc941a2e0d119d770ff1a9595ea3301f95b421b26c2`. `poc/make_badsum.py` derives
the negative control `badsum.bin` (one data byte flipped, checksum not fixed).

Reproduction (one QEMU VM at a time, about 6 minutes):
```sh
cd <report_dir>; W=_work/clean; FW=<path>/ap703w6_em_2_2_0.zip
bash poc/emu/extract.sh "$FW" "$W/extract"        # zip -> .VUP strips -> UBI -> squashfs rootfs
bash poc/emu/fetch_kernel.sh "$W"                 # Debian arm64 kernel + modules (sha256-checked)
python3 -I poc/forge_vup.py "$W/extract/zip/ap703w6_em_2_2_0/AP-703W6_Em.bin" "$W/forged.bin"
python3 -I poc/make_badsum.py "$W/forged.bin" "$W/badsum.bin"
bash poc/emu/build_vm.sh emulation_evidence "$W" "$W/forged.bin" "$W/badsum.bin"
bash poc/emu/run_poc.sh "$W" "$W/run" "$W/forged.bin"
```
`run_poc.sh` boots the vendor userland, runs the in-guest driver (`poc/emu/pocwatch`: login,
upload, CLI updater), then the LAN-side driver (`poc/emu/poc_web.py`), then reboots the guest.
Evidence of the last run: `poc/evidence/` (rendered into the images by `poc/make_shots.py`).
The same sequence was executed once more from an empty scratch directory after the images were
rendered; the results were identical (`poc/evidence/clean_rerun_run.log`).

## Impact
An attacker with access to the web UI — anyone on the LAN side of a factory-default device, since
the admin password is empty and HTTP is enabled on wired *and* wireless interfaces — or an attacker
who can impersonate the (unvalidated, `curl -k`) cloud download server can flash a fully
attacker-controlled firmware, including the bootloader (`0:APPSBL`): persistent compromise,
credential/PSK theft, traffic redirection, and bricking. No race or memory corruption is needed;
the only "secret" is a fixed XOR table. With a changed admin password the same chain needs admin
privileges: `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = 7.6.

## Suggested Remediation
1. Sign the update package (e.g. RSA-3072/ECDSA P-256 over a SHA-256 of the header + all strips)
   and verify the signature against a public key stored outside the updatable partitions in
   `sxcgi`, `sxfirmparse` **and** `/etc/init.d/firmware` before anything is staged or written;
   enable the SoC's secure boot so the chain continues into U-Boot.
2. Replace the empty default admin password and the password-less `root` account with per-device
   unique credentials (or a first-boot setup), and stop exposing HTTP/SSH/telnet on the wireless
   side by default.
3. Enforce TLS certificate validation in `self_firmup.sh`/`cloud_api_action.sh` (drop `-k`), and
   add version/anti-rollback comparison in `firm_check_head` (the existing `TODO`).

## Emulation Verification
- **Setup:** `full_system` emulation with `qemu-system-aarch64 -M virt -cpu cortex-a53 -accel tcg -m 1024M`
  (command in `poc/evidence/vm_cmd.txt`), booting a Debian 6.1.0-50-arm64 kernel with the vendor
  SquashFS userland as RAM root and **lighttpd, sxcgi, sxfirmparse and the init scripts unmodified**.
  The test configuration used RAM model identity (`sxromconf`), network mode "Wired only", a 5-line
  MTD partition table naming `0:APPSBL`/`rootfs`/`0:WIFIFW`, and the two test images in `/lab/poc`.
- **Observed (final run, `poc/evidence/emulation_*.log`, `lan_*.raw`):**

| Step | Result |
|---|---|
| `GET /private/mainte/firm_up_main.htm` before login | HTTP 200, body is a JS redirect to `/login.htm` (`auth = 'NG'`), no upload form |
| `POST /index.htm` with `LOGIN_PASSWORD=not-the-default` | `Failed to login.` (control: the password *is* checked) |
| `POST /index.htm` with `LOGIN_PASSWORD=` (empty) | management frameset — logged in; no cookie is issued |
| `GET /private/mainte/firm_up_main.htm` after that | the upload form (`fileupload`) |
| `POST /private/mainte/upload_main.htm` + `forged.bin` (vendor `curl` in the guest, 40 s; and again from the LAN side with `poc_web.py`) | HTTP 200 `Updating the firmware... This product will automatically reboot itself`; `/tmp/firmware/{0:APPSBL,rootfs,0:WIFIFW}` staged |
| staged `0:APPSBL` | contains `U-Boot B09-19 POC: …`; sha256 `8a140b99bd83086e0eb025e480bfcab6b55ca44ade94ca24d8ed30774ecf3471` = the decoded `0:APPSBL` extent of `forged.bin` (vendor's own extent hashes to `0bda420a64de15fc…`) |
| `sxfirmparse -f badsum.bin -d /tmp/fw_bad -c parse` (control) | `firm data is brocken`, `cannot parse data … (-22)`, exit 1, nothing staged |
| `sxfirmparse -f forged.bin -c info` / `-d /tmp/fw_cli -c parse` | `Machine:SX-ND-7350W6` / `Version:9.9.9`; parse exit 0 (23 s), staged with the marker |
| guest reboot | serial console: `Updating /tmp/firmware/0:APPSBL to /dev/mtd1` … `ERR: 0:APPSBL: update failed` (same for rootfs, 0:WIFIFW) |

![image](image/3_emulation.png)

![image](image/4_emulation.png)

The unmodified vendor parser (web and CLI) accepted the modified, correctly re-checksummed image,
staged the decoded partitions, and invoked the boot-time flash hook targeting those MTD partitions.
An additional observed behavior is that a second upload while `/tmp/firmware` already exists is
refused immediately with `Send file error` (`firm_parse_data` aborts when `mkdir()` of the staging
directory fails), which is why the PoC clears the staging directory before uploading.

## References
- Firmware URL: https://www.silex.jp/support/downfile/ap703w6_em_2_2_0.zip
- Firmware ID: B09-19
- Vendor binaries: `/usr/lib/libsxsys.so.2.0`, `/usr/sbin/sxfirmparse`, `/usr/sbin/sxcgi`,
  `/usr/sbin/self_firmup.sh`, `/etc/init.d/firmware` (all inside the SquashFS `ubi_rootfs` volume)
