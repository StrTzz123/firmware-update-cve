# Netis NC21 (MTK V4.0) — Unsigned firmware update chain, reachable without authentication through `routerd.passwd_set`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (primary); CWE-306 Missing Authentication for Critical Function (`routerd.passwd_set`) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (unauthenticated chain, factory-default state — see Impact) |
| Affected firmware | Netis(NC21)-MTK-V4.0.261030.094944.bin (V4.0.261030.094944, rootfs `/version` = 4.0) |
| SHA-256 | aa97e91fd6270936c00d5c8b3fcff22f3a99c17badefa713e67bec33ff7333d6 |
| Vendor | Netis (brand fields inside the image: Stonet-NC21, `etc/config/customer`) |
| Firmware ID | B08-29 |
| Report date | 2026-12-28 |

## Summary

Every firmware update entry point of the Netis NC21 (web upload, cloud auto-update, Mesh distribution, TR-069) ends in
`/sbin/sysupgrade`, and the only checks performed before `mtd write firmware` are the presence of an **unsigned** fwtool
metadata block whose `supported_devices` list contains the board name, and the uImage magic. No code path verifies a
cryptographic signature: `usign` exists but is only used for opkg keys and `www/cgi-bin/debug`. The vendor-modified `fwtool`
does reject images whose bytes were changed ("CRC error"), but that value is a keyless checksum that the `fwtool` shipped in
the firmware recomputes for any content. In addition, rpcd's ACL for the unauthenticated session role allows
`routerd.passwd_set`, so a LAN client that owns no credential can set the administrator password and reach the web upload.
Both were confirmed in a full-system QEMU emulation: an attacker-rebuilt image passes `sysupgrade -T`, and the end-to-end
chain zero-token `passwd_set` → login → `/cgi-bin/upgrade` returned `result: [0]`.

## Vulnerability Details

### 1. No signature verification on the update path

- `sbin/sysupgrade:131` — `sysupgrade_image_check="fwtool_check_image platform_check_image"`; the loop at `:187-197` is the
  only gate, and it is skipped entirely when `-F` is given ("Image check ... failed but --force given - will update anyway!").
- `lib/upgrade/fwtool.sh:5-49` — `fwtool_check_image` runs `fwtool -q -i /tmp/sysupgrade.meta "$1"` and then compares the
  board name with the strings in the JSON (`:25-39`). The JSON is not signed and there is no `fwtool_check_signature`.
- `lib/upgrade/platform.sh:23-30` — for board `nc21` (`*)` branch) `platform_check_image` only tests the uImage magic `27051956`.
- `lib/upgrade/common.sh:314-321` — the very same file is then written: `get_image "$1" | mtd write - "${PART_NAME:-image}"`.
- Only users of `usign -V` in the whole rootfs: `/usr/sbin/opkg-key` and `/www/cgi-bin/debug` (neither is on the update path).

![image](image/1.png)

The web entry point tests the image and then flashes it with `-F`:

![image](image/2.png)

### 2. What the vendor `fwtool` really checks (qemu-user, `qemu-mipsel -L rootfs rootfs/usr/bin/fwtool`)

Image layout (re-derived from the file, `poc/evidence/image_layout.txt`): `0x0` uImage header (64 B, covers the kernel
only) → `0x40` LZMA kernel (2,726,107 B) → `0x29991B` squashfs v4.0/xz (7,965,178 B) → `0xFF` padding → **`0xA40000`
metadata block (168 B)**. That block is: `de adc0 de` + 8 zero bytes, the 139-byte JSON
`{"supported_devices":["nc21"],"version":{...}}`, `\n`, then the vendor record `"FWx0"` + 4-byte checksum (`80 2c b2 f8`) + `01 00 00 00 00 00 00 a4`.

| `fwtool -i` on … | result |
|---|---|
| vendor image | rc=0, JSON extracted |
| vendor image with **one** byte flipped (kernel, uImage header or squashfs) | `CRC error` |
| vendor image with a JSON byte edited | `CRC error` |
| image truncated at `0xA40000` | `Data not found` |
| **any** image after `fwtool -I meta.json <image>` (vendor binary, no key) | rc=0 |

So the checksum covers the whole image, but it is not a signature: the tool that produces it is world-readable in the
firmware and needs no secret (`fwtool -I` is deterministic for identical input). Raw outputs: `poc/evidence/qemu-user_fwtool_probe*.txt`.

### 3. Unauthenticated access to the upgrade authorization surface

`uhttpd` exposes the ubus JSON-RPC endpoint `/ubus` (`etc/uci-defaults/00_uhttpd_ubus:3-6`). rpcd's ACL for the
unauthenticated role (session token of 32 zeros, the token the vendor login page itself uses in `www/js/login.js:169`)
grants `routerd.passwd_set` and `uci set/apply` on `system` and `auto_update`:

![image](image/3.png)

### 4. Other entry points (static evidence, same missing verification)

- `lib/apps/auto_update.so`: strings `0xa97c`/`0xaa4c` `wget ... "https://%s/upgrade?..." --no-check-certificate`, `0xa818`
  `md5_checksum` (taken from the same server response), `0x9818` `sysupgrade -c %s&` — no `sysupgrade -T` first.
- `usr/bin/agent_upgrade.sh:8-9,21,27` — the MD5 is taken from the URL parameter (`md5=${url##*md5=}`); `mesh_linker`
  distributes over plain HTTP (`0x20a14` `http://%s/fw.bin?md5=%s`).
- `usr/bin/apply_download.sh:61-67` calls `/usr/bin/sysupgrade_wrapper`, which does not exist in the image.

## Proof of Concept

Scripts and raw evidence are in `poc/`. All steps were executed on the server against the emulated device only.

1. Build an attacker image (`poc/build_crafted_firmware.sh`): unpack the squashfs, add
   `etc/uci-defaults/99-cve-poc-marker` (runs as root on first boot of the new firmware), repack with
   `mksquashfs -comp xz -b 262144`, concatenate vendor kernel + new squashfs + `0xFF` padding to `0xA40000`.
2. Stamp it with the vendor's own tool:
   `qemu-mipsel -L rootfs rootfs/usr/bin/fwtool -I meta.json crafted_fwtool.bin` → 10,748,068 bytes, MD5 `6f5b567653f6136250e475ed4c9ed818`.
3. Take over the administrator account without credentials (`poc/takeover_and_upload.sh`):
   `POST /ubus` `["00000000000000000000000000000000","routerd","passwd_set",{"user":"admin","pwd":"PoC-Passw0rd-123"}]` → `[0]`;
   `session login` with that password → `ubus_rpc_session`; `session access system upgrade` → `access: true`.
4. `POST /cgi-bin/upgrade?sid=<session>` with `file1=crafted_fwtool.bin` → `"result": [0]`; the device starts `sysupgrade -F -c /tmp/system.img`.

![image](image/5_emulation.png)

## Emulation Verification

- **Level: full_system** (`qemu-system-mipsel -M malta -cpu 24Kf`, kernel `vmlinux-4.19.0-21-4kc-malta`, vendor squashfs
  booted as initramfs through the IotAgentQemu live harness — the same calls as `tools/emu/emu_boot_probe.py`, boot
  `ReachOK` in 15-19 s). Vendor `busybox`, `uhttpd`, `rpcd`, `routerd`, `ubusd`, `fwtool` and `sysupgrade` run unmodified.
- Driver: `poc/emu/emu_verify3.py` (phases A/B/C, transcripts in `poc/evidence/transcript_*.txt`), run with
  `~/.conda/envs/iotverify/bin/python` from `~/IotAgentQemu`.
- Guest set-up done by the driver: `/bin/board_detect`, `/bin/config_generate`, `/etc/uci-defaults/*` (vendor first-boot
  scripts), then `/sbin/ubusd`, `/sbin/rpcd`, `/usr/bin/routerd`, `uhttpd -f -h /www -p 0.0.0.0:80 -u /ubus`.

Observed (`sysupgrade -T`, i.e. the test `www/cgi-bin/upgrade:97` runs):

![image](image/4_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Only checks are metadata + board name + uImage magic | `sh -x` trace shows exactly `fwtool -q -i`, `json_load`, `device=nc21`, `json_select supported_devices` |
| Attacker image is accepted | `sysupgrade -T crafted_fwtool.bin` → rc=0 (vendor image rc=0, re-stamped rc=0) |
| The trailer checksum is enforced but keyless | rebuilt image with the vendor trailer kept → rc=1 (`CRC error`); same image after vendor `fwtool -I` → rc=0; no metadata → rc=1 |
| Zero-token session has no upgrade right | `session access` → `{"access":false}`; `POST /cgi-bin/upgrade` with zero token → `result: [6]` |
| `routerd.passwd_set` callable unauthenticated | `[0]`, `/etc/shadow` gets `admin:$1$...`, `system.@system[0].passwd` updated |
| New password opens an admin session | `session login` → `[0,{"ubus_rpc_session":…,"acls":{…"system":["upgrade","reboot"]…}}]`; old/wrong password → `[6]` |
| CGI accepts the crafted image | `result: [0]`; `/tmp/system.img` MD5 equals the crafted image; `sysupgrade -F -c /tmp/system.img` visible in `ps` |
| Unauthenticated `uci set auto_update` | `uci set` → `[0]`, but `uci commit` → `Access denied`, `uci get` → `[6]`, `uci show` still `allow='0'` |

**Not verified / limits:** (1) the emulator has no MTD device, so `mtd write` and the final `reboot -f` could not complete
(the serial console dropped while `sysupgrade -F -c` was running); (2) the board name was set by hand (`nc21`) because
`board_detect` needs the MT7621 SoC, and `/` and `/etc` were remounted read-write (the harness ships them read-only); (3)
`appd`/`auto_update`, Mesh and TR-069 paths were not driven; (4) the uci-defaults script `00-fix-customer-stage-0` exited 1.

## Impact

An attacker on the LAN side of a router that is still in its factory-default state (no administrator password set) gets
full control in two requests, then flashes a persistent backdoored firmware — CVSS 8.7 as scored above. Independently of
that, anyone who can deliver an image to one of the other entry points (an on-path attacker against the auto-update
channel, which disables TLS certificate validation and trusts an MD5 sent in the same response; a compromised Mesh
controller) achieves the same persistent code execution as root; that path alone would be
`AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` = 7.5 and was not exercised dynamically. There is also no anti-rollback check.

## Suggested Remediation

1. Sign every release image with an offline vendor key (e.g. `usign`) and make `sysupgrade` refuse unsigned images,
   including when `-F` is given; put the public key in the bootloader as the root of trust.
2. Remove `passwd_set` and the `uci`/`auto_update` write rights from `unauthenticated.json`; install the narrower
   `unauthenticated.json.initialized` ACL as soon as an administrator password exists.
3. Enable TLS certificate validation in `auto_update.so`, fetch the checksum over an authenticated channel, and use a
   cryptographic hash instead of MD5-from-URL in `agent_upgrade.sh`.

## Verification notes

Re-verified against the real file (read-only): SHA-256, uImage/squashfs layout, and every quoted line/offset above.
Differences from the original analysis report (`analysis_batch_08/runs/B08-29/report.md`):
- **Corrected:** the image does contain a fwtool metadata block at `0xA40000` followed by a vendor `FWx0` record; the
  report states the area after the squashfs is all `0xFF`. Consequently the metadata check is active
  (`REQUIRE_IMAGE_METADATA=1`) and a plain "modify and keep the trailer" image is rejected; the image must be re-stamped.
- **Corrected:** `fwtool` is not only a metadata tool — its checksum covers the whole image. This is still not a signature
  (keyless, recomputable with the shipped binary), which was shown dynamically. The exact checksum algorithm was not
  reversed (the binary is microMIPS).
- **Qualified:** unauthenticated `passwd_set` was confirmed, but a second ACL file `unauthenticated.json.initialized`
  (without `passwd_set`) exists, and `routerd` holds the strings to install it (`routerd+0x21644`, `0x21670`,
  `killall -SIGHUP rpcd`). In the emulator the swap was triggered neither by `passwd_set` nor by `initialized=1` set
  before `routerd` started; the exposure of devices that completed the vendor setup wizard is therefore undetermined.
- **Qualified:** an unauthenticated `uci set auto_update` is accepted but cannot be committed (`commit` denied); the
  `auto_update.auto_update_set` route was not tested.
- All other line numbers and string offsets of the original report matched.

## References

- Firmware URL: https://oss.netis-systems.com/file/62izhNCJ.bin
- Firmware ID: B08-29
- Original analysis: `analysis_batch_08/runs/B08-29/report.md`, `verdict.json`
- Emulation guide: `tools/emu/EMULATION_GUIDE.md`
