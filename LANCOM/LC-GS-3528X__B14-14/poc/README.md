# Reproduction (B14-14, LANCOM LC-GS-3528X 4.30.0503-SU11)

All steps are local and offline; the firmware file is only read.

1. Digest check (no emulation needed):
   `python3 -I recompute_md5.py /path/to/LC-GS-3528X-4.30.0503-SU11.upx`
   -> `signature_type = 1`, recomputed keyless MD5 equals the stored digest (MATCH).

2. Unpack (on a host with `unsquashfs`): cut squashfs #2 at file offset 0x276335 and #3 at 0x8CC3BD,
   `unsquashfs -no-xattrs -d sq2_root sq2.squashfs`, same for sq3, then merge into `rootfs/`.

3. Harness: `python3 patch_entry.py sq3_root/usr/bin/switch_app cave.S switch_app_emu`
   (needs clang + ld.lld + pyelftools; MIPS MAP_ANONYMOUS is 0x800). Copy to `rootfs/usr/bin/`.

4. Images: `python3 make_cases.py /path/to/LC-GS-3528X-4.30.0503-SU11.upx rootfs/tmp`

5. Run: `sh run_emulation.sh rootfs rootfs/usr/bin/switch_app_emu`
   Expected `mscc_vimage_validate` return values: 1, 1, 0, 0, 0.

The harness calls only `mscc_vimage_find_tlv` (0x74A470) and `mscc_vimage_validate` (0x74AFA0);
`mscc_vimage_hdrcheck`, `firmware_check` and `upx_unpack` abort in user mode (uninitialised application state).
