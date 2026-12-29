# B12-05 PoC — forging DIR-878 (RU) 4.0.1 firmware images

All scripts were run on the Tsinghua server; `emulation_output.json` is the captured output of the
emulation run that `image/5_emulation.png` was rendered from.

| File | Purpose |
|---|---|
| `make_images.py` | `make_images.py <official.bin> <out_dir>` — official / tampered / forged / arbitrary images (Python only) |
| `repack.py` | `repack.py <official.bin> <work_dir>` — complete modified firmware `forged_rootfs.bin` (needs `unsquashfs`, `mksquashfs`; expects `rootfs/` and `rootfs.sqfs` in `work_dir`) |
| `check_trailer.py` | recomputes `MD5(key || image[0:len-20])` for the given images |
| `gotmap.py` | maps MIPS GOT slots of an ELF to symbol names (`gotmap.py <elf> <got_addr>...`) |
| `fwcheck_shim.c` | freestanding mipsel `LD_PRELOAD` harness that calls the vendor's `d_firmware_check()` |
| `run_fwcheck.sh` | guest-side script (starts syslogd, lists the images, runs the harness) |
| `emu_fwcheck.py` | boots the vendor rootfs in QEMU (IotAgentQemu `FamilyLiveRuntime`) and runs `run_fwcheck.sh` |

```sh
mkdir scratch && cd scratch && cp ../*.py ../*.c ../*.sh .
FW=/path/to/2020.06.05-13.59_DIR_878_MT7621AT_4.0.1_release.bin
dd if=$FW of=rootfs.sqfs bs=1 skip=1769472 count=7930780
unsquashfs -d rootfs rootfs.sqfs
python3 make_images.py $FW . && python3 repack.py $FW .
clang --target=mipsel-linux-gnu -march=mips32r2 -mfloat-abi=soft -fPIC -nostdlib -shared -fuse-ld=lld \
      -DMTD_SIZE=0x1000000 -o fwcheck_shim.so fwcheck_shim.c
cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python <scratch>/emu_fwcheck.py
```
