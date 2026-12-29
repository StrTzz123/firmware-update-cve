# Htek UC926S — Statically Unauthenticated Firmware-Upgrade Endpoints and Keyless Self-Embedded MD5 ROM Check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check), CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (static adjacent-LAN unauthenticated upload model; `7.5` with `AC:H` for plain-HTTP provisioning MitM; runtime unverified) |
| Affected firmware | `fw926_2.42.6.7.123_20260306.zip` (version 2.42.6.7.123, built 2026-03-06) |
| SHA-256 | `a84a0e41de52a1a621f1dece5801c822204e92044e0e178ecec633802add0065` |
| Vendor | Htek |
| Firmware ID | B14-01 |
| Report date | 2026-12-28 |

## Summary

Static reverse engineering of the Htek UC926S VoIP phone firmware (`fw926` 2.42.6.7.123, DSPG `dvf99` ARM build `usr/bin/voip`) shows two complementary defects in its firmware update design:
1. **No cryptographic signature verification (CWE-494):** neither the outer MultiRom container (`fw926.rom`) nor the inner DSPG sub-ROM (`fw920U.rom`) is protected by a digital signature or keyed MAC. Integrity is checked solely by `hl_common_file_check` (`0x4a8bd8`), which verifies `be32(header[0..3]) * 2 == file_size` and compares an unkeyed MD5 against a 16-byte digest stored inside the file's own 1024-byte header (`header+0x3f0`) after substituting two fixed constants compiled into `usr/bin/voip`.
2. **Missing authentication on upgrade/test HTTP handlers (CWE-306, static):** in the embedded civetweb registration sequence (`0x2de78–0x2e478`), `POST /upgrade_upload` (`0x32394`, registered at `0x2e170–0x2e180`) and six upgrade/test control endpoints (`/skip_rom_check`, `/allow_to_upgrade_boot`, `/upgrade_boot`, `/upgrade_oem_file`, `/enable_abyss_autotest`, `/enable_autotest_api`) do not invoke the session validator `0x4928c` used by `/**` and `/save_**`.

Because `/usr/bin/voip` blocks/crashes during hardware initialisation in QEMU (`8000000.css` / `/dev/voice0` absent on generic ARM `virt`) before starting its embedded civetweb listener, runtime reachability of the HTTP endpoints and end-to-end flash programming could not be dynamically exercised (`status: partially_confirmed`, `emulation.status: not_verified`).

## Vulnerability Details

### Firmware layout (MultiRom halfword-indexed container)

The archive contains `926/fw926.rom` (53,034,298 bytes, SHA-256 `795a27bab2f6bb560ae6ba6146f3a838ceb8adf97bff2059be3a22e9c820783b`). Its 1024-byte MultiRom header stores all sizes and offsets in **2-byte halfwords** (`byte_value = field * 2`):
- `0x00..0x03`: big-endian halfword length `0x01949e9d` (`0x01949e9d * 2 = 53,034,298` bytes = exact outer ROM size); `0x06..0x09`: version bytes `02 2a 06 07` (`2.42.6.7`); `0x0a..0x0f`: build timestamp `07 ea 03 06 0d 02` (`2026-03-06 13:02`); `0x10`: `"new_fw926.rom"`.
- `0x20..0x79` (30-byte sub-image directory entries parsed by `0x1990f0–0x199170` with `lsl #1`):
  - `file_list`: offset `0x200 * 2 = 0x400`, length `0x19 * 2 = 50` bytes (`"fw920M.rom size:14263788\nfw920U.rom size:38769436\n"`);
  - `fw920M.rom` (MediaTek MT7628 MIPS variant, SquashFS at `0x20FE79`): offset `0x219 * 2 = 0x432`, length `0x6cd2f6 * 2 = 14,263,788` bytes;
  - `fw920U.rom` (DSPG `dvf99` ARM DECT variant for UC926S, raw UBIFS at outer offset `0x142ED3A` with node magic `31 18 10 06`): offset `0x6cd50f * 2 = 0xD9AA1E`, length `0x127c98e * 2 = 38,769,436` bytes (`36.97 MiB`).
- `0x3e0..0x3ef`: ASCII version `"2.42.6.7.123"`; `0x3f0..0x3ff`: 16-byte self-embedded MD5 digest (`3b467e25976de27b61afd55657d9c812` on outer `fw926.rom`; `6e1a063fcf331780c8cef58e2248bb93` at `+0x3f0` of inner `fw920U.rom`).

The analysis targets the UC926S DSPG binary `usr/bin/voip` (ELF32 ARM EABI5 soft-float, 7,884,572 bytes, SHA-256 `142f54e4587972c252260ae99b68afec326f95d35d492d5e285b52a5107f4c10`; `LOAD` segments map code/rodata at `VA = file_offset + 0x10000` and data at `VA = file_offset + 0x20000`).

### 1. Civetweb registration of upgrade and test endpoints without session checks

Startup code at `0x2de78–0x2e478` registers URL handlers via `0x51190` (`mg_set_request_handler(ctx, uri, handler, cbdata)`) using literal-pool entries across `0x2e618–0x2e894`. Specifically, `/upgrade_upload` is registered at `0x2e170–0x2e180` (`pool 0x2e764/0x2e768`, `cbdata = NULL`), alongside the seven test/control endpoints at `0x2df40–0x2dfc8` (`pool 0x2e680–0x2e6b4`):

| URI | Literal pool | Handler VA |
|---|---|---|
| `/Abyss` | `0x2e680` / `0x2e684` | `0x35e04` |
| `/skip_rom_check` | `0x2e688` / `0x2e68c` | `0x36340` |
| `/enable_abyss_autotest` | `0x2e690` / `0x2e694` | `0x36374` |
| `/allow_to_upgrade_boot` | `0x2e698` / `0x2e69c` | `0x363a8` |
| `/enable_autotest_api` | `0x2e6a0` / `0x2e6a4` | `0x363dc` |
| `/upgrade_oem_file` | `0x2e6a8` / `0x2e6ac` | `0x36410` |
| `/upgrade_boot` | `0x2e6b0` / `0x2e6b4` | `0x36444` |
| `/upgrade_upload` | `0x2e764` / `0x2e768` | `0x32394` |

![image](image/1.png)

Each of the six control handlers at `0x36340–0x3646c` invokes a flag setter or upgrade action and then makes two calls to `0x43820` (`mg_printf`): first with format string `0x67f5b8` (`"None"`), then with the HTML body (`"<html>...Operation is successful!!!</body></html>"` at `0x67f7d8` for the four flag setters, or `"...Operating, Please Wait.."` at `0x67f6a0` for `/upgrade_oem_file` and `/upgrade_boot`). Specifically, `0x188268` clears byte `0x7746f8` (`.data`), `0x1a3088` sets `0x7c54a8 = 1`, and `0x188864` / `0x6a9ac` set the boot-upgrade and autotest flags.

![image](image/2.png)

The web session validator `0x4928c` (which checks `/hlfs/user/webID.txt`, strings `0x67fa28`/`0x67fa40`) has only four direct `bl` call sites in `.text`: `0x3364c` (`/save_**`), `0x33884` (`/**`), `0x36910` and `0x36974`. In `/upgrade_upload` (`0x32394–0x3255c`), the handler checks call idle state (`0x382918`) and upgrade state (`0x3e5310`), receives the multipart upload (`0x4f9b4`, matching `etc_ro/web/upgrade.htm:325–336` `action="/upgrade_upload"`, `<input name="Upgrade" type="file">`), and dispatches the ROM upgrade (`0x1927d4`, `0x1927c4`, `0x19c9b8`) without calling `0x4928c`, while `mg_start` (`0x2dc50–0x2dc98`) sets no `global_auth_file`. (Runtime confirmation that no indirect callback or upstream state blocks unauthenticated `POST /upgrade_upload` remains pending hardware execution.)

![image](image/3.png)

### 2. Full `UpgradeImpl_CheckRomFile` (`0x1995e0–0x199758`) and keyless self-embedded MD5 (`0x4a8bd8`)

Complete disassembly of the ROM validation path (`poc/evidence/ev4_romcheck.txt`) clarifies how `fw926.rom` is validated:
1. **MultiRom header parsing and anti-repeat check (`0x199618: bl 0x1994f8` → `0x19918c`):** `0x19918c` checks whether the uploaded file is a MultiRom container (retrying once at `0x199578–0x1995a4` after XOR-ing the 1024-byte header with `0x9f9f9f9f` if needed). Comparing the 1024-byte header against `/hlfs/rom/head/head_mutirom.bin` (`0x1991f4: bl 0x18c68c`) **rejects the image only when the header is identical to the previously installed one** (`"Download MutiRom has same head with old MutiRom!"` at `0x199454`); when the header differs (`r0 == 0`), it logs `"Download MutiRom has different head , continue..."` (`0x199210`), saves the new header to `head_mutirom.bin.bak`, and calls `0x1990c4` (`0x1990f0`) to locate the device's sub-ROM `fw920U.rom` (`offset 0xD9AA1E`, `length 38,769,436` bytes).
2. **Free-space check (`0x199658–0x19972c`, previously misread as a file-size cap):** after verifying call idle state (`0x19964c: bl 0x382918`), `UpgradeImpl_CheckRomFile` queries `FlashLeftSpace` (`0x4805b4`) and `/tmp` free space (`0x480580`) and compares each 64-bit byte count against `0x2800000` (`41,943,040` bytes = `40 MiB`). The `bhs 0x199640` branches at `0x1996a8` and `0x1996c0` **return `0` (success) when free space is at least 40 MiB**; only when free space is below 40 MiB does execution enter `0x1996c4–0x19972c` (`"don't has enough space, tmp left space:[%llu], need min len:[%llu]"`). Thus the 53 MB outer `fw926.rom` is not rejected by `0x2800000`, and its extracted UC926S sub-ROM `fw920U.rom` is 36.97 MiB.
3. **Keyless self-embedded MD5 (`0x18de94–0x18ded4` → `hl_common_file_check` @ `0x4a8bd8`):** ROM header verification checks `be32(header[0..3]) * 2 == file_size` and calls `hl_common_file_check(path, 1)`. For `mode = 1` (1024-byte header), `0x4a8bd8` saves the 16-byte digest from `header+0x3f0`, overwrites `header[4..7]` in memory with the fixed constant `bc bc ca f5` (`0x4a8fc8`) and `header[0x3f0..0x3ff]` with the fixed 16-byte constant `b2cecafd09cac7b7f1ccf9caac09b7e2` (`0x715928`), computes `MD5Init`/`MD5Update`/`MD5Final` (`0xd8d5c`/`0xd8dac`/`0xd8e68`) over the entire file, and compares the result with the saved `header+0x3f0`. Recomputing this formula reproduces both `fw926.rom` (`3b467e25976de27b61afd55657d9c812`) and `fw920U.rom` (`6e1a063fcf331780c8cef58e2248bb93`) byte-for-byte. No asymmetric signature, public key or secret key is used anywhere in the ROM validation or post-write MD5 read-back path.

![image](image/4.png)

### 3. Factory test handler and plain-HTTP provisioning strings

`GET /enable_abyss_autotest` (`0x36374` → `0x1a3088`) sets `0x7c54a8 = 1`. `/Abyss` (`0x35e04`) references factory command strings `MonkeyTest`, `GetPhoneStatus`, `ProvisionTest`, `FactoryReset`, `UpgradeTest`, `LaunchApp` (file offsets `0x6aab54–0x6aaba0`) and log string `"Upgrade test start! upgrade url : %s"` (file offset `0x6ab198`; exact request parameter parsing and gate `0x1a309c` were not dynamically verified). The binary also embeds a default plain-HTTP provisioning URL string `http://192.168.0.254:80/newfm` (file offset `0x6a33d8`).

## Static Verification & Evidence

No exploit was executed against hardware, and the embedded HTTP server could not be reached in QEMU (below). All static evidence artifacts and reproduction scripts are in `poc/` (`poc/README.md`, `poc/evidence/ev1_url_table.txt` through `ev5_form.txt`):
- `ev1_url_table.txt`: disassembly of `0x2e170–0x2e180` (`/upgrade_upload` → `0x32394`) and `0x2df40–0x2df50`, plus decoded literal-pool pairs (`0x2e680–0x2e6b4`, `0x2e764`).
- `ev2_handlers.txt`: disassembly of `0x36340–0x3646c` showing flag writes and `mg_printf` string literals (`"None"`, `"Operation is successful!!!"`, `"Operating, Please Wait.."`).
- `ev3_auth.txt`: all four direct `.text` call sites of session validator `0x4928c` contrasted with `/upgrade_upload` (`0x32394–0x3255c`).
- `ev4_romcheck.txt`: complete disassembly of `UpgradeImpl_CheckRomFile` (`0x1995e0–0x199758`) and `hl_common_file_check` (`0x18de94–0x18ded4`, `0x4a8c98–0x4a8d14`).
- `ev5_form.txt`: `etc_ro/web/upgrade.htm:323–338` multipart upload form (`action="/upgrade_upload"`, `name="Upgrade"`).

## Emulation Verification

- **Level:** full-system QEMU attempted (`emulation.status: not_verified`).
- **Target:** DSPG `dvf99` UBIFS rootfs (`armel`), kernel `vmlinuz-6.1.0-50-armmp`, `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512`, driven via `~/IotAgentQemu` `MicroVmSubstrate` (guest `192.168.0.1`, host port forward to guest `:80`; archived harness scripts in `emulation_evidence/scripts/` and commands in `emulation_evidence/commands.sh`; `_work/` scratch directory was removed after log capture).
- **Observed (`emulation_evidence/boot_run1.txt`, `boot_run2.txt`, `ev6_emulation.txt`):** the guest boots in ~12 s and launches `/usr/bin/voip`. `/css/cssload.sh` blocks waiting for `/sys/bus/platform/devices/8000000.css/state` (absent on `virt`). With that loader stubbed, a worker thread probes `/dev/voice0` (`ENOENT`) and dereferences a NULL callback (`SIGSEGV` at `pc=0x00000000`, fault `0x6c`, `voip` exits 139 before opening any listening socket). When the faulting thread is parked via `emulation_evidence/scripts/segv.c`, the main initialisation thread remains blocked, `netstat -ltn` shows no listener after 60 s, and all 9 HTTP probes time out (an exploratory placeholder-node check noted in `emulation_evidence/notes.md` likewise opened no socket; its raw log was not separately archived).
- **Result:** runtime reachability of the civetweb handlers and end-to-end ROM unpacking/flashing are **not dynamically verified**; overall report status is `partially_confirmed` based on static binary analysis.

![image](image/5_emulation.png)

## Impact

Assuming runtime reachability matches the static civetweb registration table (`POST /upgrade_upload` and control endpoints exposed without session authentication on LAN port 80), an unauthenticated adjacent attacker (`AV:A/AC:L/PR:N/UI:N`, `8.8`) — or an on-path attacker intercepting plain-HTTP provisioning traffic (`AC:H`, `7.5`) — could recompute the keyless `hl_common_file_check` MD5 digests for a modified sub-ROM/MultiRom container and trigger a firmware flash, leading to persistent root code execution, SIP credential/audio compromise, or device bricking. Physical hardware testing is required to confirm runtime endpoint behaviour and flash activation end to end.

## Suggested Remediation

1. Enforce session authentication (`0x4928c`) on `/upgrade_upload` and all upgrade/debug handlers, and remove `/skip_rom_check`, `/enable_abyss_autotest`, `/enable_autotest_api` and `/Abyss` from production builds.
2. Replace `hl_common_file_check`'s unkeyed self-embedded MD5 with cryptographic signature verification (e.g. Ed25519 or RSA-PSS) against an immutable public key before unpacking or writing flash, enforced in both user space and the bootloader.
3. Require HTTPS with certificate validation for auto-provisioning and firmware downloads.

## Verification notes

Re-verified directly against `fw926_2.42.6.7.123_20260306.zip`:
1. **MultiRom halfword container & `hl_common_file_check` (`0x4a8bd8`):** resolved the apparent size discrepancy between the 53 MB outer `fw926.rom` and `0x2800000` (40 MiB): `0x2800000` in `UpgradeImpl_CheckRomFile` (`0x199658–0x19972c`) is a minimum free-space threshold (`bhs` returns 0), while the UC926S DSPG sub-ROM `fw920U.rom` is 38,769,436 bytes; both outer and inner containers use `hl_common_file_check` (`header+0x3f0` MD5 with fixed constants `bcbccaf5` and `b2cecafd09cac7b7f1ccf9caac09b7e2`), and `head_mutirom.bin` is only checked to skip re-flashing an identical MultiRom header.
2. **`/upgrade_upload` registration:** decoded from the full literal pool `0x2e618–0x2e894` at `0x2e170–0x2e180` (`0x2e764` = `0x32394`, `0x2e768` = `"/upgrade_upload"`).
3. **Offsets & strings:** Abyss command table file offsets are `0x6aab54–0x6aaba0` and `"Upgrade test start! upgrade url : %s"` is at `0x6ab198`; the first `mg_printf` call in `0x36340–0x3646c` prints `"None"` (`0x67f5b8`), followed by `"Operation is successful!!!"` (`0x67f7d8`) or `"Operating, Please Wait.."` (`0x67f6a0`).
4. **Unverified items:** dynamic HTTP responses, indirect/downstream runtime gating, consumer of `0x7746f8` (`/skip_rom_check`), Abyss gate `0x1a309c` parameter handling, and the 13 MB resource region between the MTK and DSPG partitions.

## References

- Firmware URL: https://fm.htek.com/rs/fw/elpis/htek/fw926_2.42.6.7.123_20260306.zip
- Firmware ID: B14-01
- Batch analysis: `analysis_batch_14/runs/B14-01/report.md`, `verdict.json`
- CWE-494, CWE-306, CWE-345
