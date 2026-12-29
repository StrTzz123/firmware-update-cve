# Static Verification Notes — B14-01 (Htek UC926S)

Dynamic execution did not reach the HTTP listener in QEMU because `/usr/bin/voip` blocks/faults on missing DSPG DECT hardware (`8000000.css` / `/dev/voice0`; see `../emulation_evidence/notes.md`). All findings in this directory are static binary and container verification artifacts.

## Summary of Static Findings

1. **MultiRom container and keyless self-embedded MD5 (`hl_common_file_check` @ `0x4a8bd8`):**
   - `fw926.rom` (53,034,298 bytes) uses 2-byte halfword offsets/lengths (`be32(header[0..3]) * 2 == file_size`, `0x01949e9d * 2 = 53,034,298`) and embeds `fw920M.rom` (`@0x432`, 14,263,788 B) and `fw920U.rom` (`@0xD9AA1E`, 38,769,436 B).
   - Both `fw926.rom` and `fw920U.rom` store an unkeyed 16-byte MD5 at `header+0x3f0` computed with fixed binary constants (`header[4..7] = bcbccaf5`, `header[0x3f0..0x3ff] = b2cecafd09cac7b7f1ccf9caac09b7e2`), with no cryptographic signature.
   - In `UpgradeImpl_CheckRomFile` (`0x1995e0–0x199758`), `/hlfs/rom/head/head_mutirom.bin` only prevents re-applying an identical MultiRom header (differing headers continue), and `0x2800000` (40 MiB) is the minimum required free space on Flash and `/tmp` (`bhs` returns 0).
2. **Statically unauthenticated civetweb handlers:**
   - `/upgrade_upload` → `0x32394` is registered at `0x2e170–0x2e180` (`pool 0x2e764/0x2e768`, `cbdata = NULL`) and does not call session validator `0x4928c`.
   - Flag setters `/skip_rom_check` (`0x36340`), `/enable_abyss_autotest` (`0x36374`), `/allow_to_upgrade_boot` (`0x363a8`), `/enable_autotest_api` (`0x363dc`) emit `"None"` followed by `"Operation is successful!!!"`; upgrade triggers `/upgrade_oem_file` (`0x36410`) and `/upgrade_boot` (`0x36444`) emit `"None"` followed by `"Operating, Please Wait.."`.

## Static evidence (`evidence/`)

| File | Content |
|---|---|
| `ev1_url_table.txt` | civetweb registrations at `0x2e170–0x2e180` (`/upgrade_upload`) and `0x2df40–0x2df50`, plus decoded literal-pool pairs (`0x2e680–0x2e6b4`, `0x2e764`) |
| `ev2_handlers.txt` | handlers at `0x36340–0x3646c` and their `mg_printf` string literals |
| `ev3_auth.txt` | the four `.text` call sites of session validator `0x4928c` vs. `/upgrade_upload` (`0x32394–0x3255c`) |
| `ev4_romcheck.txt` | full disassembly of `UpgradeImpl_CheckRomFile` (`0x1995e0–0x199758`) and `hl_common_file_check` (`0x18de94–0x18ded4`, `0x4a8c98–0x4a8d14`) |
| `ev5_form.txt` | `etc_ro/web/upgrade.htm` lines 323–338 (`action="/upgrade_upload"`, `name="Upgrade"`) |
| `mkev.py` | helper script used during initial extraction |
