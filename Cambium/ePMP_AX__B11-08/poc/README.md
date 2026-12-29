# PoC — Cambium ePMP AX 5.6.0: unsigned firmware accepted by U-Boot web-failsafe recovery mode (B11-08)

All scripts were run on the analysis server (Python 3.11). Only `poc/disasm_uboot.py` and
`poc/emu_uboot_simage_check.py` need extra modules (capstone / unicorn, both present in the `iotverify`
conda env); everything else uses the Python standard library plus `openssl` for `fit_tool.py verify`.
Nothing here needs a vendor secret: the bootloader only compares CRC-32 values.

| File | Purpose |
|---|---|
| `fit_tool.py` | stdlib FIT (FDT) reader/writer: `info` (list sub-images and hash algorithms), `extract` (dump all `/images/*` blobs), `verify` (CRC-32 of every node, SHA-256 vs the signed manifest, `openssl dgst` DSA verification) |
| `disasm_uboot.py` | annotated ARM disassembly of a range of `openwrt-ipq807x-u-boot.mbn` (string and call targets resolved) |
| `build_forged_recovery_image.py` | builds the forged FIT images: default = vendor `manifest` verbatim + attacker `script` (CRC-32 recomputed); `--patch-full`, `--tamper-ubi`, `--bad-crc`, `--bad-sku`, `--sysupgrade` |
| `emu_uboot_simage_check.py` | executes the vendor U-Boot functions `cambium_simage_check()` and `fit_image_check_hashes()` in Unicorn on a given image |
| `emu_fullsystem.py` | boots the vendor rootfs once in the IotAgentQemu full-system harness and runs `sw-upgrader -t` / `sysupgrade --test` in the guest (JSON log) |
| `shots/*.json` | `tools/shot/shot.py` specs of `image/1..5` (code and command output embedded) |
| `evidence/` | raw outputs: `fit_verify.txt`, `fit_images_list.txt`, `emu_uboot_simage_check.txt`, `emu_boot_probe.json`, `emu_fullsystem*.json`, `uboot_disasm_*.txt`, `flash_scr_lines_1-40.txt`, and the two small forged images (`forged_recovery.img`, `forged_sysupgrade.img`) |

## Reproduce

```sh
IMG=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_11/cambium/ePMP-AX-v5.6.0.img   # read-only
W=$(mktemp -d); cd <report_dir>/poc
python3 fit_tool.py info  $IMG --out $W/images.tsv
python3 fit_tool.py extract $IMG $W/unpack                      # -> $W/unpack/{script,manifest,manifest_dgst,ubi-*,u-boot-ipq807x-*,...}
ubireader_extract_images -o $W/ubi $W/unpack/ubi-dcf446f473bdf8423189a762d6c5ec0934f6b021
unsquashfs -d $W/sqfs $W/ubi/*/img-*_vol-ubi_rootfs.ubifs        # rootfs (squashfs), key at etc/ssl/public/dsa_pub.pem
python3 fit_tool.py verify $IMG $W/verify $W/sqfs/etc/ssl/public/dsa_pub.pem

# forged recovery image (and the variants used in the report)
python3 build_forged_recovery_image.py $IMG $W/forged_recovery.img
python3 build_forged_recovery_image.py $IMG $W/forged_bad_crc.img --bad-crc
python3 build_forged_recovery_image.py $IMG $W/forged_bad_sku.img --bad-sku
python3 build_forged_recovery_image.py $IMG $W/stock_script_swapped.img --patch-full
python3 build_forged_recovery_image.py $IMG $W/tampered_ubi.img --tamper-ubi
python3 build_forged_recovery_image.py $IMG $W/forged_sysupgrade.img --sysupgrade

# bootloader logic: vendor code under Unicorn
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
U=$W/unpack/u-boot-ipq807x-616e70c33449f90b9b5c8cdc177a1783b7606121
python3 disasm_uboot.py $U 0x4a95d520 0x4a95d6a4
python3 emu_uboot_simage_check.py $U $IMG:stock $W/forged_recovery.img:forged_recovery \
       $W/tampered_ubi.img:tampered_rootfs $W/forged_bad_crc.img:bad_crc $W/forged_bad_sku.img:bad_sku

# Linux side: full-system QEMU (one VM)
cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python <report_dir>/poc/emu_fullsystem.py \
    --rootfs $W/sqfs --forged-recovery $W/forged_recovery.img --forged-sysupgrade $W/forged_sysupgrade.img \
    --stock $IMG --out $W/emu_fullsystem.json          # add --tampered $W/tampered_ubi.img --with-stock for the sw-upgrader runs
pgrep -a qemu-system                                     # must show nothing from this run
```

## What each step shows

* `fit_tool.py verify` — all 98 FIT hashes are `crc32`; the DSA-1024 signatures verify; 91/91 payload digests match
  the manifest; `script` (`flash.scr`) and `version` are covered by no signature.
* `emu_uboot_simage_check.py` — `cambium_simage_check()` returns 0 (accepted) for the stock image, the forged image and
  the tampered-rootfs image; it returns 1 only for the bad-SKU control. `fit_image_check_hashes()` on the `script` node
  returns 1 (ok) whenever the CRC-32 was recomputed and 0 for the stale-CRC control.
* `emu_fullsystem.py` — `sysupgrade --test` returns 0 for a forged FIT with a single fake `ubi-*` section;
  `sw-upgrader -t` cannot get past platform detection on the emulated machine (error state 8 for every image).

## Limits of the PoC

* The bootloader was not run on hardware or in qemu-system (IPQ807x is not modelled): the HTTP upload, the hush
  `source` command and the flashing itself were **not** executed. In the Unicorn run `printf`, `puts` and `getenv`
  are stubs (`getenv("machid")` = `801d080`).
* The forged `script` only prints markers; it contains commented examples of what a malicious script could do.
* `emu_fullsystem.py` replaces `reboot` and `mtd` by stand-ins that print their arguments; nothing is flashed.
* Guest command lines must stay below 180 bytes (serial console limit of the harness).
