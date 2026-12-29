# TP-Link Deco X50 (X50 3.0) — hard-coded RSA-2048 private key in `luci.model.tmp_decrypt` exposes the Deco app's cloud-account credentials

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key) |
| CVSS 3.1 | 4.8 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:N/A:N` |
| Affected firmware | `X50_3.0_en_1.3.0_Build_20240227_Rel._41642_EU_JP_SE_up.zip` — X50(3.0) v1.3.0 Build 20240227 Rel. 41642 (inner `..._up.bin`, sha256 `68589997…c9b0db7`) |
| SHA-256 | `d1d5261fe827d51ed0a6e67f9cbc2c41144bfe330fe286cb0a67f43903461ad8` |
| Vendor | TP-Link |
| Firmware ID | B16-30 |
| Report date | 2026-12-28 |

## Summary

The Deco firmware ships a complete RSA-2048 private key as a string constant of the LuCI module
`/usr/lib/lua/luci/model/tmp_decrypt.lua`. The module's only purpose is to decrypt, with
`openssl rsautl -decrypt`, the fields that the Deco phone app sends RSA-encrypted to the device:
`cloud_account.username` and `cloud_account.password` (the user's TP-Link ID e-mail and password),
submitted by the `admin/mobile_app/*` and `admin/cloud` LuCI controllers during app onboarding and
account sync. Because the key is compiled into a publicly downloadable image it is identical on every
unit running this firmware and known to anyone who downloads it. An attacker who observes one such
app-to-device exchange on the LAN (same segment or on-path) can recover the cloud-account e-mail and
password in clear text with the firmware's own tools. Firmware-signature verification is not affected.

## Vulnerability Details

**Where the key is.** `usr/lib/lua/luci/model/tmp_decrypt.lua` (3282 bytes, sha256 `d5852787…8cebc3`) is not
plain Lua but stripped Lua 5.1 bytecode (header `1b 4c 75 61 51`, "Lua 5.1.5 (double int32)" build). Its main
chunk keeps 40 constants; K12–K38 (file offsets `0x21c`–`0x947`) are the 27 lines of a PKCS#1 PEM
`RSA PRIVATE KEY`, 2048-bit, e = 65537, which the module concatenates at load time (instructions 18–45:
`LOADK` × 27, `CONCAT R7..R33`). The key parses as valid (`openssl rsa -check` → `RSA key ok`, run with
the firmware's own OpenSSL 1.0.2d) and its SHA-256 is
`8b1ea6a396f594b5656e059a289e9183b915ec9787099268679f3e5237aabd21`.

![image](image/1.png)

**What the module does** (reconstructed from the bytecode; source line numbers are the ones stored in the
function headers):

```lua
local key_file        = "etc/tmp_private_key.pem"                       -- K11, relative to the CWD (/)
local tmp_private_key = "-----BEGIN RSA PRIVATE KEY-----\n" .. "..."   -- K12..K38
local function write_key_file()   -- 48-57: io.open(key_file,"w+"):write(tmp_private_key); f:close()
local function truncate_key_file()-- 59-68: io.open(key_file,"w+"):write("")             ; f:close()
local function rsa_decrypt(cipher) -- 70-82:
    local out, code = call_output_shell(string.format("openssl rsautl -decrypt %s %s", "", '-inkey "etc/tmp_private_key.pem"'), cipher)
    if code == 0 then return out end                                   -- stdin = cipher, stdout = plaintext
local function decrypt_b64(s)      -- 84-87: return rsa_decrypt(nixio.bin.b64decode(s))
function tmp_handle_string(s)      -- 90-102
    write_key_file(); local out = decrypt_b64(s); truncate_key_file()
    if out ~= nil then return nixio.bin.b64encode(out) end            -- base64 of the plaintext
end
```

The key file is only ever written from the embedded constant: `tmp_private_key.pem` is referenced by no other
file in the rootfs, and the per-device key generator `usr/bin/luarsa_keys_gen` (→ `uci accountmgnt.keys.n/e/d`)
is never invoked — its init script `etc/init.d/luarsa_keys_gen:7-9` has the call commented out (the script is
still linked as `S48luarsa_keys_gen`). So one static key protects every unit of this firmware.

![image](image/2.png)

**Who feeds it secrets.** `tmp_handle_string` is called by five modules (bytecode, found with the constant-pool
listing of `poc/lua51_disasm.py --strings`): `controller/admin/mobile_app/cloud.lua` (functions at source lines
1345-1389, 1391-1428, 1558-1581), `controller/admin/cloud.lua` (1716-1739, 1741-1764),
`controller/admin/mobile_app/quick_setup.lua` (224-275, 277-664, 816-882, 995-1185),
`controller/admin/mobile_app/device.lua` (1983-2275) and `model/iot_tapo.lua` (36-41). In every call site
that was disassembled (cloud.lua 1345/1391/1558, quick_setup 224/277/816/995, device.lua 1983, iot_tapo 36)
the arguments are `cloud_account.username` (or `.email`) and `cloud_account.password`; the sync function at
cloud.lua 1345-1389 stores the results as `password_base64` / `email_base64` for `sync_cloudAccount` (the two
functions of `admin/cloud.lua` carry the same constants as cloud.lua 1391/1558). The decrypted values then go to
`accountmgnt.compare_cloud_password` / `set_device_account_temporary` / `cloud_update_owner_info`, i.e. they are
the TP-Link ID credentials the Deco is being bound to. Wi-Fi passwords (`wireless.password`) are not passed to
this function.

![image](image/3.png)

## Proof of Concept

All steps use the firmware's own binaries under `qemu-aarch64` (script: `poc/poc_l2_usermode.sh <rootfs> <out>`,
rootfs = `unsquashfs` of the SquashFS volume extracted from the UBI image at offset `0x1814` of the `.bin`):

1. **Extract the key** — `python3 -I poc/extract_key.py rootfs/usr/lib/lua/luci/model/tmp_decrypt.lua k.pem`
   concatenates K12..K38 and cross-checks each PEM line against the raw file (27/27 verbatim at `0x21c..0x947`).
2. **Validate with the firmware's OpenSSL 1.0.2d** — `openssl rsa -in k.pem -check -noout` → `RSA key ok`,
   `Private-Key: (2048 bit)`; derive the public half with `-pubout`.
3. **Produce the kind of blob the app sends** — encrypt `Lab-Deco-Cloud-Pw#2024` with the public key
   (`openssl rsautl -encrypt -pubin`, i.e. RSA/PKCS#1 v1.5 — the padding `rsautl -decrypt` expects) and base64 it.
4. **Attacker, offline** — `openssl rsautl -decrypt -inkey k.pem -in ct.bin` → `Lab-Deco-Cloud-Pw#2024`.
5. **Device-side routine** — `lua poc/poc_drv.lua <base64 blob>` calls the unmodified
   `require("luci.model.tmp_decrypt").tmp_handle_string()` → `TGFiLURlY28tQ2xvdWQtUHcjMjAyNA==`, which decodes to
   `Lab-Deco-Cloud-Pw#2024`. A syscall trace shows the module creating `etc/tmp_private_key.pem` and forking
   `/bin/sh -c "openssl rsautl -decrypt -inkey \"etc/tmp_private_key.pem\""`.

![image](image/4_emulation.png)

## Emulation Verification

Two levels were run; raw logs are in `poc/emu/`.

**Level 2 — qemu-user (`qemu-aarch64 -L <rootfs>`):** the output above (`poc/emu/usermode_run/`). Steps 2–4 ran
the firmware's `usr/bin/openssl` (1.0.2d) directly; step 5 ran the firmware's `usr/bin/lua` (5.1.5), `nixio.so`
and the byte-compiled module. Caveat: the `sh`/`openssl` child forked by the module was executed by the host
(no `binfmt_misc`), which is why the child's deprecation notice comes from the host's OpenSSL 3.6.5 — see
`poc_l2_usermode.sh`.

**Level 1 — full-system QEMU (`qemu-system-aarch64 -M virt`, Cortex-A53, TCG, 768 MB):** the vendor rootfs is
packed as an initramfs with the Alpine `6.12.115-0-virt` kernel (the firmware's own 5.4.124 kernel has no driver
for QEMU's virt UART/NIC), `poc/emu/build_vm.sh` + `poc/emu/run_vm.py`; boot recipe taken from
`emulation_evidence/` (Codex run of 2026-12-28). The firmware's own `/sbin/init` (procd) brought up `ubus`, the
rc.d chain and the vendor services unchanged; the PoC commands are baked into the guest script
`poc/emu/observe` and run inside the guest with firmware binaries only. Observed (`poc/emu/fullsystem_run/observer.log`):

- end-of-boot marker `/tmp/dut_bootdone` present at uptime 76.8 s; `uhttpd` on `0.0.0.0:80` and `:443`,
  `tmpsvr` on `127.0.0.1:20002`/UDP `20002` (the uhttpd process shown runs with `cwd=/`, so the module's
  relative path `etc/tmp_private_key.pem` is `/etc/tmp_private_key.pem`);
- `lua /lab/poc.lua <blob>` in `/` → `tmp_handle_string()` returned `TGFiLURlY28tQ2xvdWQtUHcjMjAyNA==`
  → `Lab-Deco-Cloud-Pw#2024`; `/etc/tmp_private_key.pem` did not exist before and is 0 bytes after the call;
- a 50 ms poller copied the key file during the call: 27 PEM lines, SHA-256
  `8b1ea6a3…abd21` — byte-identical to the key statically extracted from the firmware image; the firmware's
  `openssl rsa -check` prints `RSA key ok` on it;
- attacker step inside the guest with the firmware's openssl and that key: `Lab-Deco-Cloud-Pw#2024`.

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| PEM constant K12..K38 in `tmp_decrypt.lua` | runtime key file dumped in the VM has the same SHA-256 |
| module writes `etc/tmp_private_key.pem`, runs `openssl rsautl -decrypt -inkey …`, truncates the file | seen in `-strace` and in the VM (file 0 bytes afterwards) |
| routine returns base64 of the RSA plaintext | `tmp_handle_string()` → base64 → `Lab-Deco-Cloud-Pw#2024` |
| key is a valid RSA-2048 key | firmware OpenSSL 1.0.2d: `RSA key ok` |

Not verified: no exchange with the real Deco app was captured (the blob was produced by us with the public
half of the leaked key, PKCS#1 v1.5 because that is what `rsautl -decrypt` accepts by default), so the app's
exact JSON envelope, its padding choice and whether it talks HTTP or HTTPS to the device are not confirmed; the
path from a specific HTTP form to the account-check function was not traced; Wi-Fi/switch hardware is absent in
the VM. No QEMU process was left running.

## Impact

An adjacent (same LAN segment or on-path) attacker recovers the TP-Link ID e-mail and password that the Deco app
hands to the device during onboarding, account transfer/sync or the Tapo IoT integration (`iot_tapo.lua:36-41`), without any privilege on
the device: the RSA layer that is meant to protect these fields against exactly this observer provides no
protection once its private half is public. The credentials are reusable at TP-Link's cloud service (and
elsewhere if the password is reused), and the same account is the login used for Deco management. The impact is
confidentiality only for this finding; in particular the image-signature check in `nvrammanager` is intact, so
this does **not** enable flashing modified firmware.

## Suggested Remediation

1. Stop shipping a private key: give each unit its own key pair at first boot (the firmware already contains
   `luarsa_keys_gen`, currently disabled) or let the app establish a session key with the device during
   pairing; never derive confidentiality from a secret compiled into a public image.
2. Protect the app→device channel with properly authenticated TLS (pinned device certificate) instead of
   field-level RSA under a fleet-wide key, so that an on-path observer cannot capture usable material.
3. Treat the leaked key as compromised for every product/firmware version that embeds it: invalidate the
   scheme in app and firmware updates and force users to re-enter cloud credentials on updated firmware.

## References

- Firmware URL: https://static.tp-link.com/upload/firmware/2024/202403/20240318/X50_3.0_en_1.3.0_Build_20240227_Rel._41642_EU_JP_SE_up.zip
- Firmware ID: B16-30 (analysis: `analysis_batch_16/runs/B16-30/report.md`)
- On-device artifacts: `usr/lib/lua/luci/model/tmp_decrypt.lua` (sha256 `d58527879393a5443d5072ff4f66351c30166aca06f804a8934db0bada8cebc3`),
  callers `usr/lib/lua/luci/controller/admin/{cloud.lua,mobile_app/cloud.lua,mobile_app/quick_setup.lua,mobile_app/device.lua}`, `usr/lib/lua/luci/model/iot_tapo.lua`
- PoC and tooling: `poc/` (`extract_key.py`, `lua51_disasm.py`, `poc_l2_usermode.sh`, `poc_drv.lua`, `emu/`)

## Verification notes

Re-verified against the real image (unpacked read-only into `_work/`, deleted afterwards); differences from
`analysis_batch_16/runs/B16-30/report.md`:

- **Corrected — what is decrypted.** The original report speaks of "login / onboarding sensitive parameters"
  and "recovering the login password". The call sites decrypt `cloud_account.username` and
  `cloud_account.password` (TP-Link ID credentials), not the device login password; `tmpsvr` (TMP, port 20002)
  is not involved — the helper is called from LuCI HTTP controllers served by `uhttpd`. Consequently the
  claimed "management-plane takeover" is not supported by what was verified; the report scores confidentiality
  of the cloud credentials (4.8) instead of a management compromise.
- **Added — file format and exact location.** `tmp_decrypt.lua` and its callers are byte-compiled Lua 5.1 (lnum
  build), not source; the key is constants K12..K38 at `0x21c`–`0x947`, the routine is defined at source lines
  90-102 of the lost source. The original report gave no line numbers.
- **Added — one caller.** `controller/admin/mobile_app/cloud.lua` also calls `tmp_handle_string` (four
  functions, incl. the account check at 1558-1581) and was missing from the original list; the other four
  call sites of the original report were confirmed, with the decrypted fields now named per call site.
- **Added — dynamic proof.** The pending item of the original report ("dynamic PoC showing that a real
  encrypted field can be decrypted") is closed for the firmware's routine (user-mode and full-system), with
  the limits listed under Emulation Verification.
- **Not verified.** The original claim that all Deco models share this key: only this image was examined.
  Firmware-signature findings of the original report (issues 2–5) were not re-tested.
