# PoC and evidence — Cambium cnMatrix EX (EXTX) 5.0.3-r4, B11-07

Everything here was produced on the server from `cnMatrix-EXTX-5.0.3-r4.tar.gz`
(sha256 `44cec820…1457e07`). No real device or network was touched; the vendor code only ran under
QEMU (`qemu-system-arm` / `qemu-arm 10.2.1`) inside an unprivileged user namespace.

| File | Purpose |
|---|---|
| `unpack_fw.py` | read-only extraction (Python stdlib): tar.gz → uImage → zImage → initramfs cpio → `rootfs/` |
| `verify_offline.py` | parses `etc/official.crt` / `etc/developer.crt` and checks the shipped `image.sign` with both keys |
| `emu/l1_boot.py` | Level 1: boots the unmodified vendor initramfs with the harness armmp kernel and logs the serial console |
| `emu/make_harness.py` | builds the Level-2 copy of `ISS.exe` for the CLI handler (entry → stub, 3 I/O helpers → stdin/stdout stubs) |
| `emu/run_l2.sh` | runs the handler in a chroot jail whose `/etc` is the firmware's own `/etc`; cases `wrong`, `enable`, `disable` |
| `emu/make_verify_harness.py` | builds the Level-2 copy whose driver calls the unmodified `verifyImageFileSignature` with key #1 and key #2 |
| `emu/make_testkey.py` | throw-away RSA-4096 stand-in for the developer key + bundle `[official.crt + test cert]` + signed tampered image |
| `emu/run_verify.sh` | runs one verifier scenario (`<name> <trust-anchor.crt> <image> <sig>`) |
| `emu/chroot_exec.py` | `unshare -Urmn` + optional tmpfs/bind mounts + `chroot` + exec of the static `qemu-arm` |
| `evidence/disasm_cli_cust_boot_allow_dev_key.txt` | capstone listing of the handler (literal pool resolved) — screenshot 1 |
| `evidence/disasm_dispatch_and_dual_key_verify.txt` | CLI dispatch and dual-key verification — screenshot 2 |
| `evidence/static_check.txt` | `/etc` certs, command strings, offline signature check — screenshot 5 |
| `evidence/l1_boot_probe.txt`, `evidence/l1_console_full.txt` | Level-1 attempt: `NoWebDaemon`, serial console of the manual boot |
| `evidence/l2_cli_wrong.txt`, `l2_cli_enable.txt`, `l2_cli_disable.txt` | raw output of `run_l2.sh` — screenshot 3 |
| `evidence/verify_scenarios.txt` | raw output of the five `run_verify.sh` scenarios — screenshot 4 |
| `evidence/harness_patches.txt` | every byte changed in the scratch copies of `ISS.exe`, with sha256 of original and copy |

## Reproduce

```sh
P=~/.conda/envs/iotverify/bin/python; RD=<this report dir>; W=$RD/_work      # scratch, delete afterwards
python3 -I $RD/poc/unpack_fw.py <cnMatrix-EXTX-5.0.3-r4.tar.gz> $W/unpack     # -> $W/unpack/{pkg,rootfs,rootfs.cpio}
# Level 1
cd ~/IotAgentQemu && $P ~/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py --rootfs $W/unpack/rootfs --probe "GET /"
$P -I $RD/poc/emu/l1_boot.py --kernel ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp --initrd $W/unpack/rootfs.cpio --log $W/console.log --max 120
# Level 2, CLI handler
R=$W/unpack/rootfs
$P -I $RD/poc/emu/make_harness.py $R/usr/bin/ISS.exe $W/ISS_harness.bin
for c in wrong enable disable; do $RD/poc/emu/run_l2.sh $R $W/ISS_harness.bin $W $c; done
# Level 2, vendor verifier (needs `cryptography`)
$P -I $RD/poc/emu/make_testkey.py $W/testkey $R/etc/official.crt $W/unpack/pkg/cnMatrix-EXTX-5.0.3-r4.img
$P -I $RD/poc/emu/make_verify_harness.py $R/usr/bin/ISS.exe $W/ISS_verify.bin
V=$RD/poc/emu/run_verify.sh; PK=$W/unpack/pkg; TK=$W/testkey
$V $R $W/ISS_verify.bin $W shipped_official           $R/etc/official.crt   $PK/cnMatrix-EXTX-5.0.3-r4.img $PK/image.sign
$V $R $W/ISS_verify.bin $W shipped_devbundle          $R/etc/developer.crt  $PK/cnMatrix-EXTX-5.0.3-r4.img $PK/image.sign
$V $R $W/ISS_verify.bin $W tampered_vs_official       $R/etc/official.crt   $TK/image_tampered.img          $PK/image.sign
$V $R $W/ISS_verify.bin $W tampered_signed_by_2nd_key $TK/bundle_official+test.pem $TK/image_tampered.img $TK/image_tampered.sign
$V $R $W/ISS_verify.bin $W untampered_testsig_vs_official $R/etc/official.crt $PK/cnMatrix-EXTX-5.0.3-r4.img $TK/image_untampered.sign
```

## What is and is not vendor code in the Level-2 runs

- **CLI handler (`ISS_harness.bin`, 237 changed bytes).** ELF `e_entry`, two literal-pool words of
  `cli_cust_boot_allow_dev_key` (`CliPrintf`, `CliFlush`) and the body of `CliReadPassword` (which needs a live
  CLI session). The handler body at `0x01b2f548`, its `strcmp("go-cnMatrix")` branch, `unlink` and both
  `symlink` calls are unmodified and so is the vendor `libc-2.15.so` that executes them.
- **Verifier (`ISS_verify.bin`, entry + bodies of `CliReadPassword`/`CliGetChar`/`CliChangePath`).** The driver
  only loads the certificates (same `BIO_new_file` → `PEM_read_bio_X509` → `X509_get_pubkey` calls as
  `agentImageUnpack`), reads the 512-byte signature and calls `verifyImageFileSignature`; OpenSSL, `stat`,
  `FileOpen`/`FileRead` are the vendor's code. The image is copied to a tmpfs because this host's CephFS inode
  numbers exceed 32 bits, which makes the glibc-2.15 `stat()` return `EOVERFLOW` (a host artefact).
- **Stand-in key.** The developer private key is not in the firmware; `make_testkey.py` creates a throw-away
  RSA-4096 key with the same subject CN to show that the second certificate of the trust anchor is honoured.
  The real developer key and a complete upgrade through the running `ISS.exe` were not exercised.
