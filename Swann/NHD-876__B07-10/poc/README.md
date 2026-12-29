# PoC — Swann NHD-876 (B07-10): unsigned firmware update

All commands run on the server from the report directory, with the firmware file read-only.
Environment: `export PATH=$HOME/.conda/envs/iotverify/bin:$PATH` (capstone, unicorn, jefferson; `liblzo2.so.2`
from the system). Nothing here touches a real device.

```
IMG=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_07/swann/Flash_NHD-876_SD1FM1WL0RB0SR0P-SWANN_NHD-v01.00.230109.1501.img

# 1. unpack: 2BL partition table, CIMG containers (LZO via liblzo2), flat application image
python3 -I poc/unpack_fw.py "$IMG" _work/unpack                       # -> poc/evidence/unpack_fw.txt
jefferson _work/unpack/part_app.bin -d _work/rootfs                   # JFFS2: config/, www/, sysinfo/

# 2. annotated disassembly of the vendor checks (no symbols in the image)
python3 -I poc/disasm.py _work/unpack/rtthread.bin 0xA0164830 0xA0164940   # ut_fwimg_upgrade_check_buffer
python3 -I poc/disasm.py _work/unpack/rtthread.bin 0xA0164FB0 0xA0165064   # ut_fwimg_verify_image_file
python3 -I poc/disasm.py _work/unpack/rtthread.bin 0xA010A7CC 0xA010A944   # apl_sd_upgrade (SD card)

# 3. function-level emulation of the vendor code (Unicorn): forged images vs. the real checks
python3 -I poc/emu_fwimg_check.py _work/unpack/rtthread.bin "$IMG"     # -> poc/evidence/emu_fwimg_check.txt

# 4. screenshots for the report
python3 -I poc/make_shots.py .                                         # -> image/*.png, specs in poc/shots/
```

## What `emu_fwimg_check.py` does

Maps the real `rtthread.bin` at `0xA0000000` and calls:

* `ut_fwimg_upgrade_check_buffer(buf, &flag)` @0xA0164830 — run by `noodles_cmd_upgrade()` on an uploaded buffer
  (network path). Input: a pmg container `[0x400-byte header {0x20150422, 0x400, len, 0}; MD5(payload) at +0x14]`
  followed by a full-flash image in which 9 bytes were changed.
* `ut_fwimg_verify_image_file("/sd/upgrade/Flash.img", md5_text)` @0xA0164FB0 and the header comparison at 0xA01647D4 —
  run by `apl_sd_upgrade()` (SD-card path). The "SD card" is a Python dictionary served through stubbed `fopen`/`fread`.

Stubs (everything that needs the RT-Thread kernel, flash or a file system): `rt_malloc`, `rt_free`, `rt_kprintf`
(text is captured), `fopen`/`fread`/`fclose`/`fgets`, `ut_fwimg_read_imginfo` (returns the stock 0x400-byte flash header)
and `get_mtd_info`. The MD5, `memcmp`, `strcmp` and all parsing code executed is the vendor's, unmodified.

Expected result (see `evidence/emu_fwimg_check.txt`):

| input | vendor function returns |
|---|---|
| forged pmg container, digest recomputed by the attacker | 0, log `Verify pmg format image file md5 ok` |
| same container, one payload byte flipped afterwards | −1, log `Invalid upgrade image data: verify md5(...) != buffer md5(...)` |
| forged `Flash.img` + `Flash.md5` = MD5(forged) | 0 |
| forged `Flash.img`, no `Flash.md5` on the card | 1 (no digest compared) |
| forged `Flash.img` + the vendor's original digest | −1, log `verify md5 fail` |
| stock image + its own digest / random bytes + own digest | 0 / −1 |

## Forging an image for a real device (not carried out)

1. Copy the stock image, change what you need (e.g. content of the `kernel`/`app` partitions), set the crc32 field
   (entry +0x34) of every changed partition to a new value so that the partition is selected for writing.
2. SD card: `/sd/upgrade/Flash.img` = the image; `/sd/upgrade/Flash.md5` = its MD5 as text (optional);
   `/sd/upgrade/uboot_en` (empty) to also write `uboot` and `bootstrap`; `/sd/upgrade/opt` containing `anyway`
   to ignore the version. Insert the card and power-cycle.
3. Network: pmg container as above, sent through the "noodles" `UPGRADE` exchange.

## Files

* `unpack_fw.py`, `disasm.py`, `emu_fwimg_check.py`, `make_shots.py` — scripts.
* `evidence/` — raw outputs: unpack log, annotated disassembly of every function quoted in the report,
  the Unicorn log, the key/credential check (`hardcoded_key_and_credentials.txt`, no private key material),
  U-Boot strings.
* `shots/` — screenshot specs for `tools/shot/shot.py`.
