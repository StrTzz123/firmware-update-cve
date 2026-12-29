# B03-20 PoC — Yeastar TA410/TA810 41.19.12.23 update packages

Builds an update image the device accepts although its root filesystem was modified, plus two controls.
Everything needed (container layout, ZipCrypto password, `firmware_info` cipher, MD5 fields) comes from the
device-side binaries of the firmware itself (`/bin/firmware_detect`, `/bin/ysunzip`, `firmware_update`).

| File | Purpose |
|---|---|
| `repack.py` | stdlib only: `unpack` (ZipCrypto decrypt + tar), `tamper` (rebuild the multi-file uImage with a new ramdisk, CRCs recomputed), `seal` (tar + ZipCrypto), `info` (decode/encode `firmware_info`), `check` |
| `decode_info.py` | decode / encode `firmware_info` (two 65-char alphabets from `firmware_update`) |
| `make_poc.sh` | end-to-end build: `images/official.bin`, `poc.bin`, `poc_wrongpw.bin`, `poc_stalemd5.bin`; also extracts `<work>/rootfs` (debugfs) |
| `disasm.py` | annotated ARM disassembly (capstone + pyelftools) used for `image/2.png` |
| `emu/xh.go` | static x86-64 trampoline: re-enters `qemu-arm -L /` on the untouched vendor ELF (no binfmt_misc on the host) |
| `emu/i2cshim.c` | `LD_PRELOAD` stand-in for the DM2016 I2C eeprom (freestanding ARM, built with clang/lld); loaded but never reached |
| `emu/jail_build.sh` | builds the jail: copy of the vendor rootfs with 106 ELFs / 208 busybox applets fronted by the trampoline |
| `emu/jail_inner.sh`, `emu/jail_run.sh`, `emu/case.sh` | one private user+mount+pid+net namespace per run, chroot, then the `persistent_mount.sh:26` call |

## Run (Tsinghua server)

```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_03/yeastar/Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin
W=$PWD/work                                   # scratch; delete afterwards
bash poc/make_poc.sh $W $FW                   # ~1 min; prints the firmware_info diff and the image hashes
unzip -P qazxcvvfrewsd321 -t $W/images/poc.bin      # testing: firmware.tar OK
bash poc/emu/jail_build.sh $W
for i in official poc poc_wrongpw poc_stalemd5; do bash poc/emu/jail_run.sh $W $i; done
cat $W/l2/out/poc.txt $W/l2/out/poc_wrongpw.txt
```

The ZipCrypto header bytes are random, so `poc.bin` gets a new sha256 on every build.

## What is and is not shown

* Shown (vendor binaries, unmodified, under `qemu-arm`): the hard-coded password decrypts the image
  (`ysunzip`), `/bin/firmware_detect` extracts it and launches the package's updater; the repacked image behaves
  exactly like the official one; an image sealed with another password is rejected.
* Not shown: `firmware_update` itself does not start under `qemu-arm` 10.2.1 on this host (exit 1 before the
  first guest instruction), so its MD5 / version checks and the NAND write are not observed dynamically, and the
  `poc_stalemd5.bin` control only demonstrates that the package is decrypted and extracted.
* The injected boot script is harmless: it appends a line to a log file and touches a file under `/persistent`.
