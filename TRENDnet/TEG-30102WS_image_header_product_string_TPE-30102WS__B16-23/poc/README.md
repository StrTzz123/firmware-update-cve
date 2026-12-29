# PoC — TRENDnet TEG-30102WS v1.00.21 (B16-23): unkeyed MD5 firmware "signature"

All commands run on the Tsinghua server (conda env `iotverify` on `PATH`, `clang`/`lld`, `qemu-system-mipsel`,
`~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta`). The firmware file is only read.

| file | purpose |
|---|---|
| `mfi_tool.py` | parse (`info`), re-compute the digests (`verify`) and forge (`forge`) a `.mfi`: replaces a TLV payload, fixes `signed_end`, stores `MD5(img[0:0x68] ‖ 16×00 ‖ img[0x78:signed_end])` at 0x68. `--no-restamp` keeps the old digest (control). |
| `fwcheck_preload.c`, `build_fwcheck.sh` | dependency-free mipsel shared object whose constructor calls `firmware_check()` @0x62d720 and the two primitives of the **unmodified** vendor `/usr/bin/switch_app`, then exits 42 (accepted) / 43 (rejected). Built `-msoft-float -nostdlib` (a hard-float object is refused by the vendor ld.so). |
| `emu/mkinitramfs.py`, `emu/init.sh`, `emu/guest_fwcheck.sh`, `emu/run_fullsystem.py` | boot the vendor rootfs as a Malta initramfs with the vendor `/sbin/init` + `inittab`, and run the three harness invocations on the serial console. |
| `emu/console_excerpt.py` | readable excerpt of the serial log (PoC lines with their line numbers, other lines counted). |
| `xref.py`, `elfstr.py` | call-site scan (capstone) and string lookup for the stripped `switch_app`. |
| `disasm/` | `llvm-objdump` listings of `FirmwareDownload::check`, `firmware_check`, `mscc_vimage_validate`, `mscc_vimage_stage2_check_tlv`, the caller scan and the annotated excerpts used for the screenshots. |
| `make_shots.py` | re-render `image/*.png` with `tools/shot/shot.py`. |
| `../emulation_evidence/fwcheck_*` | raw outputs of the run documented in the report (`console.log` is the untouched serial log). |

## Reproduce

```sh
cd <report_dir>
bash poc/run_all.sh '/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_16/trendnet/FW_TEG-30102WS_v1(1.00.21).zip' _work
```

Expected decisive lines (guest serial console):

```
--- image orig.mfi: sha256=df6a0bf8… size=12470263
[B16-HARNESS] firmware_check(image, len)  -> rc=0x00000000  (ACCEPTED)      # official image
--- switch_app exit status: 42
--- image forged.mfi: sha256=6f5cec2d… size=17233911          (sha256 differs per rebuild: squashfs build timestamp)
[B16-HARNESS] firmware_check(image, len)  -> rc=0x00000000  (ACCEPTED)      # tampered rootfs, MD5 re-stamped
--- switch_app exit status: 42
--- image forged_nostamp.mfi: sha256=7634dd21…
[B16-HARNESS] firmware_check(image, len)  -> rc=0xffe30017  (REJECTED)      # same tamper, original MD5 kept
--- switch_app exit status: 43
```

Return conventions: `firmware_check()` → `mesa_rc` (0 = accepted); `mscc_vimage_validate()` and
`mscc_vimage_stage2_check_tlv()` → boolean (1 = valid).

Notes: `qemu-mipsel` user mode is not usable for this PoC — the stage-2 TLV offsets of the official image are not
4-byte aligned and qemu-user raises SIGBUS instead of the MIPS kernel's unaligned-load fix-up. In the guest the
vendor trace layer prints `[bt]` backtraces (`No registration for module_id=28`) because the trace modules are not
registered before `main()`; they are harmless. No flash is written and the live Web/CLI endpoints are not used.
