# QTECH QWP-86 — Hard-coded fleet-wide IPsec PSK lets an adjacent attacker impersonate the controller, and the update path accepts unsigned firmware

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials); secondary CWE-347 (Improper Verification of Cryptographic Signature), CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `qtech_qwp-86_v1.14.0-e.bin` (Wimark Firmware v1.14.0-e r0-febbf24, OpenWrt 23.05 base, aarch64/musl) |
| SHA-256 | `d5f85f27605ee7a8ae0ba14286ffd71be576ce7343977bc30f1c575c1fb6fe19` |
| Vendor | QTECH (firmware by Wimark Systems; `DISTRIB_ID='Wimark Firmware'`) |
| Firmware ID | B16-12 |
| Report date | 2026-12-28 |

## Summary
The QWP-86 access point is managed by a cloud controller over an IKEv2 tunnel and MQTT. The firmware image ships one
pre-shared key for that tunnel (`usr/lib/lua/cpeagent/ipsec/ipsec.secrets`), identical on every device that runs it,
and the tunnel is configured with
`rightauth=psk` / `rightid=%any`, which is the mode the device selects by default because the certificate service
(`wimark.apcm`) is not part of the firmware. Anyone who downloads the firmware can therefore act as the controller from
the AP's network side. Controller messages reach `wimark.firmware2 download/share/upgrade` (and generic `sh`/`lua`
operations), and the device-side gate never verifies the vendor signature: `/usr/bin/ucert` is missing and
`fwtool_check_signature()` returns success when the tool is absent. In QEMU, an attacker-rebuilt image whose ucert
signature no longer matches the payload was reported `valid: true` and handed to `sysupgrade` by the vendor update code.

## Vulnerability Details

### 1. Management-channel trust anchor: one PSK for the whole fleet (CWE-798)
- `usr/lib/lua/cpeagent/ipsec/ipsec.secrets` is a single-line file (73 bytes) holding one strongSwan entry,
  ` : PSK "kJ:,+syL…AAW"`. The empty ID field means the key matches **any** peer identity.
- `usr/lib/lua/wtm/tunnels/ipsec.lua:222-237` (`ipsec_setup`) asks the ubus object `wimark.apcm` for a device
  certificate (`crypto_path()`, lines 67-80). The service does not exist in the image, so the `else` branch runs:
  line 235 calls `ipsec_prepare_psk_config()`, line 119 adds `include /usr/lib/lua/cpeagent/ipsec/ipsec.secrets`
  to `/etc/ipsec.secrets`, and line 236 logs `Cryptographic secrets not detected. Using PSK`.
- The PSK template `usr/lib/lua/wtm/templates/ipsec_psk.conf.template` sets `leftauth=psk` (17), `rightauth=psk` (21),
  `rightsubnet=10.9.0.1/32` (22) and **`rightid=%any` (30)** with `auto=start` (31): the peer is authenticated by
  possession of the shipped key only. `etc/config/wimark:2` defaults `tunnel` to `ipsec`; `S39wtm`, `S40cpeagent` and
  `S90ipsec` are enabled in `etc/rc.d`.
- The peer address comes from UCI, DHCP option 43 or the LAN-resolved name `WIFI-CONTROLLER.localdomain`
  (`usr/lib/lua/wtm/wtm.lua:328-375`; this is the `right=` value rendered at boot in the emulated device). After the tunnel, `wtm-forwarder` relays `127.0.0.1:1883` to `10.9.0.1:1883`.
- `cpeagent` turns controller messages into local calls: `usr/lib/lua/cpeagent/static/static-firmware.lua:55-71`
  (`PUB_download2`/`PUB_share2`/`PUB_upgrade2` → `wimark.firmware2`), and `usr/lib/lua/cpeagent/cpe.lua:145-150,160`
  execute controller-supplied shell/Lua as root (`register_operation` at 754-755).

![image](image/1.png)

### 2. The device never verifies the firmware signature (CWE-347)
- The vendor image **is** signed: at offset 15308808 the fwtool metadata JSON (`supported_devices`:
  `qtech,qwp-86`), its usign signature (15309108) and a ucert blob (15309270, pubkey "Local build key" at 15309360,
  payload signature at 15309464, `signed by key 491b8c6abaa45e5b`). The device carries the matching key in
  `/etc/opkg/keys/491b8c6abaa45e5b`.
- `/usr/bin/ucert` is not shipped (only `fwtool` and `usign` are present) and nothing in the rootfs sets
  `REQUIRE_IMAGE_SIGNATURE` (`lib/upgrade/platform.sh:1` sets `REQUIRE_IMAGE_METADATA=1` only). The vendor-added
  block `lib/upgrade/fwtool.sh:4-10` (not in upstream OpenWrt) returns 0 when `ucert` is missing, so the real check
  at lines 21-22 (`fwtool -T | ucert -V -P /etc/opkg/keys`) is unreachable.
- `usr/libexec/validate_firmware_image:42-44` therefore always reports `fwtool_signature: true`; `sbin/sysupgrade:327-339`
  continues whenever `valid` is 1.
- What does remain is not a security control: `fwtool_check_image` runs `fwtool -i`, which enforces the device match
  and a **plain rolling CRC32** stored in the two `FWx0` trailer headers (vendor `fwtool` exits 1 with one flipped
  payload byte; both CRC fields are recomputed in seconds — see PoC).

![image](image/2.png)

### 3. Cloud update path: caller-supplied URL and MD5, no signature (CWE-494)
`usr/lib/lua/selfupgrade2.lua` (ubus object `wimark.firmware2`, started at boot by `etc/init.d/wimark-selfupgrade:29-35`):
- `download(url, md5sum)` (274-290) writes `curl -f -o /tmp/fw_selfupgrade.bin <url>` into a shell script through
  `build_cmdline`/`download_async` (50-56, 73-84); the MD5 comes from the same message.
- `download_complete_handler` (508-521) only logs `Hashes do not match` and keeps the file; `upgrade()` (314-359)
  never reads that result. With `force_upgrade=false` it runs `sysupgrade --test` (325-330), with `true` it runs
  `sysupgrade --force` (337-338).
- `share()` (296-304) symlinks the pending image into `/www/fw_selfupgrade.bin`, served by uhttpd on `0.0.0.0:80`.
- The legacy service behaves the same: `selfupgrade.lua:17` uses plain-HTTP storage, `:188` `wget --no-check-certificate`,
  `:262,271-277` skip even the MD5 when `force_integrity` is set (auto-mode is off by default, `:19`).

![image](image/3.png)

## Proof of Concept
Attacker steps (lab reproduction in `poc/`; nothing was run against real devices):
1. Extract the PSK from the public firmware image (`unsquashfs` → `usr/lib/lua/cpeagent/ipsec/ipsec.secrets`).
2. From the AP's LAN side or an on-path position, answer as the controller peer (`rightid=%any` + PSK) and send the
   controller's `firmware` requests `download2 {"url": …, "available_md5": …}` and `upgrade2 {"force_upgrade": false}`
   (dispatched to `Firmware:PUB_download2` / `PUB_upgrade2`, `usr/lib/lua/cpeagent/static.lua:1140-1142`).
3. Build the image: `poc/make_forged_image.py <vendor.bin> <rootfs> <squashfs-tools-dir> <work> <out.bin>` repacks
   the rootfs with a marker in `etc/rc.local` plus `www/poc-marker.txt`, replays the vendor trailer and recomputes the
   two CRC32 fields. Result: 16,128,824 bytes, SHA-256 `18b6dde3807cb308247d393181df4afcf4abe0065557e02b5477d3fa51298eed`.
4. Full-system reproduction: `poc/emu/mkinit.py` → `poc/emu/run_vm.py` (details below). The raw logs are in
   `emulation_evidence/report_run/`.

## Emulation Verification
- **Level: full_system.** `emu_boot_probe.py` reports `UnsupportedArch` for aarch64 (`emulation_evidence/boot.json`), so
  the vendor user space was booted as an unmodified initramfs (all 3,309 non-root SquashFS entries) with the generic OpenWrt
  23.05.5 armsr/armv8 kernel 5.15.167 (SHA-256 `89b6ebd2…2760f`, checked against the upstream `sha256sums`): the vendor
  FIT kernel (MT7981) produced no serial output on QEMU virt (no PL011/virtio drivers in it, `kernel-drivers.txt`). `qemu-system-aarch64 -M virt -cpu cortex-a53 -smp 4 -m
  1024 -accel tcg,thread=multi … -netdev user,restrict=on,hostfwd=tcp:127.0.0.1:<p>-10.0.2.15:80/443`, no disk.
- Lab-only additions: `dev/console`, a board-name hook (`qtech,qwp-86`), a mock `factory` MTD (without it
  `selfupgrade2.lua:144` aborts at start), the two images under `/lab/www`, and `poc/emu/guest_poc.sh`.
- Observed (serial console, 183 s run):
  - Web UI up (`GET /` 200, `GET /cgi-bin/luci/` 403 login); boot-time state shows the hard-coded key included in
    `/etc/ipsec.secrets`, the rendered `rightauth=psk` / `rightid=%any`, and `wtm: Cryptographic secrets not detected. Using PSK`.

  ![image](image/4_emulation.png)

  - Vendor image: `validate_firmware_image` → `valid: true`; vendor `usign` verifies the ucert signature against the
    payload (`OK`).
  - Forged image via the vendor `download` path with a wrong MD5: `Hashes do not match: expected '000…', got '7d6504fa…'`
    — the file stays in `/tmp/fw_selfupgrade.bin`, state `IDLE`.
  - `share()` → `GET http://127.0.0.1:<p>/fw_selfupgrade.bin` with no credentials returns 200 and all 16,128,824 bytes
    (MD5 identical to the forged image).
  - Device-side gate on the forged image: `fwtool_signature: true, fwtool_device_match: true, valid: true`;
    `sysupgrade --test` exits 0, while the vendor `usign` says `verification failed` for the same payload.
  - `upgrade {"force_upgrade": false}` → `state: UPGRADING`; the vendor `sysupgrade` ran up to
    `Performing system upgrade…` and stopped only at `cannot find ubi mtd partition rootfs` (no NAND on QEMU virt).

  ![image](image/5_emulation.png)

- **Not verified in emulation:** the IKEv2 handshake/impersonation itself and MQTT delivery (strongSwan cannot start on
  the generic kernel: `unmet dependency: CUSTOM:kernel-ipsec`, see `emulation_evidence/fixture/console.log:1622`) and
  the final NAND write. The ubus calls that `PUB_download2`/`PUB_upgrade2` make were invoked directly instead.

## Verification notes
- Re-verified against the firmware (read-only extraction): every file, string and offset cited above.
- Line-number corrections to `analysis_batch_16/runs/B16-12/report.md`: `fwtool.sh` fail-open block is 4-10 (not 3-9)
  and the unreachable check is 12-24 (not 12-22); `validate_firmware_image` handles the signature result at 42-44 (not
  47-49); the `sysupgrade` gate is at 327-339 (not 279-291); the PSK fallback in `ipsec.lua` is at 229-237 (not ~186-190);
  `selfupgrade2.lua` `download_async` is 73-84 and the MD5 handler 508-521 (not 352-358); `selfupgrade.lua`
  `fileurl_to_md5url` is 150-153 (not 200-203).
- **Addition:** the original report says only "unauthenticated metadata + tar structure checks" remain. In fact
  `fwtool -i` enforces a keyless CRC32 over the image (`CRC error` otherwise). This does not change the conclusion — the
  CRC is recomputable — but a forged image must be re-stamped, which the PoC does.
- The root-password-hash and shell-injection findings of the original report (issues 4 and 5) are not part of this report.

## Impact
An adjacent attacker (same LAN segment, e.g. answering the controller discovery, or anywhere on the AP–controller path)
who holds the public firmware can take the controller's place, run commands as root on every AP of the fleet and flash
an attacker-built firmware that the device accepts as a valid upgrade: persistent full control of the device and of all
traffic passing through it. The legacy HTTP auto-update path is additionally exposed to a plain network MITM.
`AV:A/AC:L`: no credentials, race or user interaction are needed, but the attacker must be adjacent or on-path.

## Suggested Remediation
1. Remove the shared PSK; provision a per-device certificate/key and make PSK authentication with `rightid=%any`
   impossible (fail closed when `wimark.apcm` is unavailable).
2. Ship `ucert`, set `REQUIRE_IMAGE_SIGNATURE=1`, and refuse to flash when the signature tool or signature is missing.
3. Verify images before download/upgrade with the vendor key (not MD5), restrict `force_integrity`/`force_upgrade`,
   stop serving `/www/fw_selfupgrade.bin` without authentication, and drop TLS verification bypasses.

## References
- Firmware URL: https://ftp.qtech.ru/Wireless/AP%20FW/QWP-86/qtech_qwp-86_v1.14.0-e.bin
- Firmware ID: B16-12
- Evidence: `emulation_evidence/` (earlier boot records and the PoC run), `poc/` (image builder, QEMU harness, guest PoC)
