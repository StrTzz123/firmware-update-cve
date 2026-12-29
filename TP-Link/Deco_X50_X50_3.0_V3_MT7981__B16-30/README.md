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

## CVE Submission Summary

TP-Link Deco X50 (X50 3.0) firmware v1.3.0 Build 20240227 Rel. 41642 ships a hard-coded RSA-2048 private key inside the LuCI module `luci.model.tmp_decrypt` to protect the Deco app's cloud-account credentials. Because the private key is identical across devices and publicly extractable from the firmware image, an adjacent network observer can decrypt captured app-to-device fields and recover the user's TP-Link ID credentials in cleartext. The finding was dynamically confirmed by running the unmodified vendor module and OpenSSL under QEMU and verifying byte-identical key recovery and decryption.

- **Affected Product & Firmware:** TP-Link Deco X50 (X50 3.0 / V3 hardware, MediaTek MT7981), firmware `X50_3.0_en_1.3.0_Build_20240227_Rel._41642_EU_JP_SE_up.zip` (v1.3.0 Build 20240227 Rel. 41642).
- **Vulnerability Type & CWE:** CWE-321 (Use of Hard-coded Cryptographic Key); CVSS 3.1: 4.8 (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:N/A:N`).
- **Vulnerable Component / Function:** `/usr/lib/lua/luci/model/tmp_decrypt.lua` (`tmp_handle_string`, PEM constants K12–K38 at `0x21c`–`0x947`), called by LuCI controllers `admin/cloud.lua`, `admin/mobile_app/{cloud,quick_setup,device}.lua`, and `model/iot_tapo.lua`.
- **Attack Vector & Preconditions:** Adjacent (same LAN segment or on-path) unauthenticated attacker passively observes one RSA-encrypted app-to-device exchange during onboarding, account sync, or IoT integration; user interaction (app onboarding/account operation) is required.
- **Confirmed Impact:** Recovery of the user's TP-Link ID e-mail (`cloud_account.username`) and password (`cloud_account.password`) in cleartext (confidentiality impact only; firmware signature verification is unaffected).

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
Dynamic verification confirmed that the runtime key written by the unmodified module is byte-identical
to the embedded PEM constant and successfully decrypts ciphertext produced with its public half.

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

## Emulation Verification

Two levels were run; raw logs are in `poc/emu/`.

**Level 2 — qemu-user (`qemu-aarch64 -L <rootfs>`):** the output above (`poc/emu/usermode_run/`). Steps 2–4 ran
the firmware's `usr/bin/openssl` (1.0.2d) directly; step 5 ran the firmware's `usr/bin/lua` (5.1.5), `nixio.so`
and the byte-compiled module (`poc_l2_usermode.sh`).

**Level 1 — full-system QEMU (`qemu-system-aarch64 -M virt`, Cortex-A53, TCG, 768 MB):** the unmodified vendor
rootfs is packed as an initramfs and booted with the Alpine `6.12.115-0-virt` kernel using
`poc/emu/build_vm.sh` + `poc/emu/run_vm.py`. The firmware's own `/sbin/init` (procd) brought up `ubus`, the
rc.d chain and the vendor services unchanged; the PoC commands are baked into the guest script
`poc/emu/observe` and run inside the guest with firmware binaries only. Observed (`poc/emu/fullsystem_run/observer.log`):

- end-of-boot marker `/tmp/dut_bootdone` present at uptime 76.8 s; `uhttpd` on `0.0.0.0:80` and `:443`,
  `tmpsvr` on `127.0.0.1:20002`/UDP `20002` (the uhttpd process runs with `cwd=/`, so the module's
  relative path `etc/tmp_private_key.pem` resolves to `/etc/tmp_private_key.pem`);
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

## References

- Firmware URL: https://static.tp-link.com/upload/firmware/2024/202403/20240318/X50_3.0_en_1.3.0_Build_20240227_Rel._41642_EU_JP_SE_up.zip
- Firmware ID: B16-30
- On-device artifacts: `usr/lib/lua/luci/model/tmp_decrypt.lua` (sha256 `d58527879393a5443d5072ff4f66351c30166aca06f804a8934db0bada8cebc3`),
  callers `usr/lib/lua/luci/controller/admin/{cloud.lua,mobile_app/cloud.lua,mobile_app/quick_setup.lua,mobile_app/device.lua}`, `usr/lib/lua/luci/model/iot_tapo.lua`
- PoC and tooling: `poc/` (`extract_key.py`, `lua51_disasm.py`, `poc_l2_usermode.sh`, `poc_drv.lua`, `emu/`)
