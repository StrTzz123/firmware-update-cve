# Schneider Electric SpaceLYnk — firmware update has no signature verification (forged image accepted and flashed)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW2_6_0-HW_2_X_X_HW_3_X_X-sL.zip` → `spaceLYnk-2.6.0_hw2.xx_hw3.xx.img` (SpaceLYnk FW 2.6.0, HW 2.x / 3.x) |
| SHA-256 | `01b7dd092d5e6cd43ae5901c93e3f9d59bbb69510ae460bdfe9ecf5b534066f3` (zip), `265445998dbadfaab367e2bf0166f741d62878ddbe357273545bcc8ced3a870a` (img) |
| Vendor | Schneider Electric |
| Firmware ID | B08-10 |
| Report date | 2026-12-29 |

## Summary
The SpaceLYnk web firmware upgrade accepts any file whose first four bytes are `SLX6` and whose second
segment is a valid gzip stream. There is no signature, no MAC, no vendor key anywhere in the rootfs, the
kernel segment of the image is written to the eMMC without any check at all, and nothing compares versions.
A user of the web administration account — which ships with the default password `admin` and is served
over plain HTTP — can therefore flash a fully attacker-controlled firmware. This was reproduced in
full-system QEMU: the unmodified vendor web stack returned `1` (image accepted) for a forged image and
`/sbin/sysupgrade` then overwrote the kernel partition with attacker bytes and rebooted the device.

## Vulnerability Details
**Container format** (`/sbin/fwsplit`, 4,167-byte ARM ELF). An image is `"SLX6"` + 8-byte ASCII decimal
kernel-segment length + kernel segment + gzip(tar rootfs); the stock file is 18,268,030 bytes with a
1,637,813-byte kernel segment. `fwsplit` only imports `malloc, free, strlen, read, write, open, close,
lseek, memcmp, fputs, stat, atoi` (+libc/libgcc): no hashing or crypto code exists. Its only size rule is
`sub r3,sb,#0x200000; cmp r3,#0x1e00000; bls` (file offset 0x61c-0x624), i.e. 2 MiB ≤ file size ≤ 32 MiB.

**The only check** is `check_image()` in `/lib/upgrade/common.sh:152-159`: it reads the 4-byte constant
`SLX6` from `/lib/upgrade/header` and runs `fwsplit "$image" data "$header" | gunzip -t`. That is a magic
comparison plus the gzip CRC32 — both trivially produced by an attacker with `gzip`.

![image](image/1.png)

**Write path.** The same `check_image` is the only gate in `/sbin/sysupgrade:25` and in
`/lib/flashsys/upgrade/check.sh` (used by the web upload). `platform_do_upgrade()` then writes the kernel
segment to `/dev/mmcblk0p1` unchecked, erases the rootfs and extracts the data segment over it.
`common.sh`, `platform.sh` and `sysupgrade` contain no version or downgrade logic (the UI text says
"firmware downgrade is not supported", but nothing enforces it).

![image](image/2.png)

**Reachability.** nginx runs as root (`/etc/nginx.conf:1`) and listens on port 80 and 443 (`:40-41`).
`/flashsys/<module>/<action>` is handled by `/lib/flashsys/handler.lua`; the vendor accounts in
`/etc/config/httpd` are `admin/admin` and `remote/remote`. The upgrade page script stored in
`/lib/flashsys/upgrade/main.lua` posts the file field `fwfile` to `upgrade/save` and calls `upgrade/start`
when the answer is `1`. `upgrade/save.lua` (LuaJIT 2.0 bytecode) stores the upload as
`/tmp/fsfirmware.tmp`, runs `sh /lib/flashsys/upgrade/check.sh <file>`, and renames it to
`/tmp/fsfirmware.img` only when the first output character is `1`; `upgrade/start.lua` then runs
`sysupgrade /tmp/fsfirmware.img &`.

![image](image/3.png)

## Proof of Concept
1. Unpack the vendor zip and split the `.img` at offset 12 + 1637813 (stock layout, used only as reference).
2. Build the forged image — no key or password is needed:
   `python3 poc/make_forged_image.py spaceLYnk-2.6.0_hw2.xx_hw3.xx.img forged.img`
   It keeps the vendor rootfs tar, adds `/etc/B08-10_POC_MARKER` and replaces the kernel segment with
   1,637,813 bytes of ASCII text `ATTACKER-CONTROLLED KERNEL SEGMENT - B08-10 PoC`. Result: 18,270,521 bytes,
   SHA-256 `8597e0ddd618d642435025bed106cccadf274045fdb87069f9849cee0a02110e`.
3. Log in with the default password and upload the file exactly as the web UI does:
   ```sh
   curl -u admin:admin -H 'X-Requested-With: XMLHttpRequest' \
        -F 'fwfile=@forged.img' http://<device>/flashsys/upgrade/save      # -> 1
   curl -u admin:admin -H 'X-Requested-With: XMLHttpRequest' \
        --data 'data=%7B%7D' http://<device>/flashsys/upgrade/start        # -> sysupgrade runs
   ```
   Without the `X-Requested-With` header the handler answers `404`. An invalid file is refused with `0`.
4. The device flashes the image and reboots.

## Emulation Verification
Target: ARM hard-float userland (musl, LuaJIT 2.0.5, nginx), firmware ID B08-10. Raw output is kept in
`emulation_evidence/poc_run/`.

**Level 2 — vendor `fwsplit` under qemu-user** (`sh poc/fwsplit_check.sh <rootfs> <stock.img> forged.img`).
The stock image and the forged image both pass the `check_image()` pipeline; a well-formed image below the
2 MiB size rule and the forged image with magic `SLX7` are rejected.

![image](image/4_emulation.png)

**Level 1 — full-system QEMU** (`python3 poc/emu/run_poc.py --lab <lab> --img forged.img --out <out>`).
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M -accel tcg -kernel vmlinuz-6.1.0-50-armmp
-initrd initrd.cpio -append "console=ttyAMA0,115200 rdinit=/init panic=-1" -netdev user,restrict=on
(hostfwd 127.0.0.1 → guest 80/443) -device virtio-net-device -drive file=kernelpart.img,if=none
-device virtio-blk-device -no-reboot`. The vendor boot chain (`/etc/preinit` → `/sbin/init` → `rcS`,
nginx, Redis, Lua daemons) starts unmodified; the nginx worker runs as root. The same driver was run four
times with the same result (18–30 s from `start` to reboot). Observed, in order:

| Step | Request to the emulated device (plain HTTP, port 80) | Response |
|---|---|---|
| 0 | `GET /flashsys/upgrade/main`, no credentials | `401 Unauthorized` |
| 1 | same + `Authorization: Basic YWRtaW46YWRtaW4=` (admin/admin) | `200`, upgrade page (`HW: spaceLYnk (i.MX6)`, `SW: 2.6.0`) |
| 2 | same + cookie `x-login=1` only (control) | `401` — the session cookie is not enough |
| 3 | `POST /flashsys/upgrade/save`, invalid file (control) | `200`, body `0` |
| 4 | `POST /flashsys/upgrade/save`, forged image (18,270,521 B) | `200`, body `1` — **forged image accepted** |
| 5 | `POST /flashsys/upgrade/start` | `200` |
| 6 | — | console: `reboot: Restarting system` 18 s later; QEMU exits on reset |

After the reset the host-side "eMMC kernel partition" image (16 MiB, `0xFF`-filled with a vendor text at
offset 0) has a new MD5 and starts with the attacker text at offsets 0..1,637,812 — i.e.
`fwsplit "$image" kernel | dd of=/dev/mmcblk0p1 bs=1M` (`platform.sh:9`) was executed by the device.

![image](image/5_emulation.png)

**Lab modifications (not vendor code).** The generic Debian kernel has no block file-system driver, so the
rootfs is a tmpfs populated from the initramfs (`/init`), the kernel partition is a virtio disk aliased as
`/dev/mmcblk0p1` by `/lab/lab.sh`, and two lines were appended to `/etc/inittab`. All vendor files are
byte-identical to the image; `/lab/watch.sh` is an observer only and printed nothing. `emu/mkinit.py`
rebuilds the initramfs.

**Not shown in emulation.** (a) The rootfs erase/extract step (`platform.sh:16,20`) was not observed
directly: `sysupgrade` kills syslogd before printing its progress, the tmpfs rootfs is lost on reset and the
observer script failed to report it. It lies between the proven kernel write and the reboot that ends
`do_upgrade`. (b) The stock IotAgentQemu probe (`emu_boot_probe.py`) reports `BootFail` because it does not
run the nginx start script (see `emulation_evidence/README_run.md`); the earlier attempt with the rootfs as
plain initramfs could not pass the vendor `pivot_root`, so no flash happened there.

## Impact
An attacker with the web administrator password — trivially the factory default `admin/admin`, which is
also sent in clear on port 80 — installs persistent, boot-level control of the controller: kernel and
rootfs are replaced, all data on the device is exposed and can be altered, and the KNX/SCADA
automation it drives (lights, HVAC, access, energy) can be misused. Because nothing checks a version,
an older vulnerable firmware can also be re-installed ("downgrade").

## Suggested Remediation
1. Sign the firmware (e.g. Ed25519/RSA-PSS over a digest of kernel + data segments) and verify it against a
   public key stored in the bootloader **before** anything is written; have the bootloader refuse to start
   an unsigned kernel.
2. Cover the kernel segment with an integrity check too, and add an anti-rollback rule (minimum version).
3. Force a password change on first login, disable `remote/remote`, and redirect the web UI to HTTPS by
   default (`force_https` exists in `usr/share/nginx/conf.lua` but is not enabled).

## References
- Firmware URL: https://download.schneider-electric.com/files?p_Archive_Name=FW2_6_0-HW_2_X_X_HW_3_X_X-sL.zip&p_enDocType=Firmware&p_Doc_Ref=FW2_6_0-HW_2_X_X_HW_3_X_X-sL
- Firmware ID: B08-10 — `poc/` (forge tool, qemu-user check, QEMU driver, lab scripts), `emulation_evidence/`

## Verification notes
All paths and line numbers above were re-read from the firmware (zip → `.img` → gzip/tar, extracted with 7z/tar).
* Confirmed as in the original analysis: `common.sh:152-159`, `platform.sh:1-21`, `sysupgrade:25`,
  `/lib/upgrade/header` = `SLX6`, `nginx.conf:1,40-41`, `/etc/config/httpd` defaults, no signature code.
* `fwsplit` `main@0x568` in the original report is a file offset; with the PIE base 0x10000 it is
  vaddr 0x10568, and the 2 MiB–32 MiB size rule is at vaddr 0x1061c-0x10624 (checked by disassembly and
  by running the binary).
* **Corrected:** the original report says credentials travel as a replayable hash and that the session
  cookie logs the user in. In the emulated device the login is HTTP `Basic` and a request carrying only
  `Cookie: x-login=1` gets `401`.
* **Added:** `/flashsys/*` needs the `X-Requested-With: XMLHttpRequest` header (otherwise `404`); an
  invalid upload is refused with `0`.
* Not verified: whether the `remote/remote` account can reach the upgrade, what the high-entropy stock
  kernel segment contains, and whether the (not supplied) bootloader verifies the kernel at boot.
