# PoC / verification material — QTECH QSR-2200-10TBX-AC 1.2.2 (B14-23)

All scripts are Python 3 standard library only, except `verify_calls.py` (capstone from the
`iotverify` conda env). Run them from the report directory; scratch output goes to `_work/`
(delete it afterwards). The firmware archive itself is only ever read.

| File | Purpose |
|---|---|
| `emu/unpack.py` | zip → tar → zimg/gzip kernel → xz initramfs → newc cpio; reports the `METAINFO` framing and compares every manifest hash with MD5 |
| `make_forged_image.py` | attacker side: builds `evil_ok.bin`, `evil_stale.bin`, `evil_noboot.bin` and two control packages |
| `verify_calls.py` | rebuilds the Go function table of `qdman` from `.gopclntab` and walks the direct call graph of the updater package (`poc/evidence/verify_calls.txt`) |
| `l2_checkbinary.py` | Level 2 emulation: runs the unmodified vendor `fs.checkBinary` under `qemu-aarch64` in a `bwrap` jail (`poc/l2_evidence/`) |
| `emu/build_lab.py`, `emu/run_vm.py`, `emu/console.py` | Level 1 emulation: lab initramfs + SD image, one QEMU guest with an open serial console and a read-only TFTP server inside a private namespace (`poc/emu/evidence/`) |
| `evidence/`, `l2_evidence/`, `emu/evidence/`, `shots/` | captured outputs and the `shot.py` specs of the screenshots |

## Reproduce

```sh
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_14/qtech/QSR-2200-10TBX-AC_1.2.2.bin.zip
python3 -I poc/emu/unpack.py "$FW" _work/unpack
python3 -I poc/make_forged_image.py _work/unpack/payload _work/forge
cp _work/unpack/firmware.bin _work/forge/ctl_vendor_original.bin
~/.conda/envs/iotverify/bin/python -I poc/verify_calls.py _work/unpack/rootfs/qtech/qdman

# Level 2: vendor fs.checkBinary on the packages (needs clang, bwrap, qemu-aarch64)
python3 -I poc/l2_checkbinary.py _work/unpack/rootfs/qtech/qdman _work/unpack/rootfs _work/l2 \
    _work/forge/*.bin

# Level 1: full-system boot of the vendor rootfs (needs qemu-system-aarch64, unshare, mkfs.ext3, debugfs)
mkdir -p _work/dl && curl -fsSL -o _work/dl/linux \
    https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images/netboot/debian-installer/arm64/linux
curl -fsSL -o _work/dl/kernel.deb \
    https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/l/linux/linux-image-6.1.0-50-arm64-unsigned_6.1.176-1_arm64.deb
sha256sum _work/dl/*     # linux 84b9c190bb4589c4a9527e3191fec051f9f115e88f0a3e8afae96ba0dfb4dfef
                          # kernel.deb 31ba9c41615c6e3a2c5397671ecd169af9822871cf19a6ac711d56b39833bd08
python3 -I poc/emu/build_lab.py _work/unpack _work/dl _work/forge _work/emu
unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu/run_vm.py _work/emu _work/run 780' &
python3 -I poc/emu/console.py _work/emu read --all      # serial console (raw log: _work/run/console.log)
python3 -I poc/emu/console.py _work/emu stop            # terminate the VM; then check: pgrep -a qemu-system

# screenshots (the saved specs contain the literal placeholder <report_dir> in "output")
for s in poc/shots/*.json; do sed "s#<report_dir>#$PWD#" "$s" > /tmp/b14-23_spec.json
    python3 /home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py /tmp/b14-23_spec.json; done
rm -f image/*.html            # shot.py leaves an .html file next to every .png
```

## Notes on the Level-2 harness
`l2_checkbinary.py` never modifies the vendor file. It writes a scratch copy of `qdman` in which the body
of `main.main` (after its original 0x20-byte prologue) is replaced by a small stub that keeps the original
stack frame layout, calls `os.ReadFile` and the untouched vendor function `fs.checkBinary`
(`qdman/components/fs.checkBinary`, VA 0x726990, signature `([]byte, logger) ([]byte, error)`), and prints
the returned error. `checkBinary` is the check the CLI `copy … flash:image/…` path runs before anything is
written to `/boot`. Inside the jail the package under test is bind-mounted over an existing vendor file
(`/qtech/qprobe`) because the root filesystem is read-only; the emulator (`qemu-aarch64`, static-pie) is
bound over `/qtech/qpwe`.

## Notes on the Level-1 lab
The vendor ARM64 kernel (Baikal BM1000, DW-UART console) prints nothing on `qemu-system-aarch64 -M virt`,
so the untouched vendor initramfs is booted with the Debian arm64 kernel. A second initramfs layer adds
kernel modules, `/lab.sh` and a lab PID 1 that performs the actions of the vendor `/etc/inittab` but, as a
plain shell, ignores the reboot signal that `qdman` sends to PID 1 from its image-recovery path. On the
emulated board `qdipc` cannot initialise the switch ASIC and `qdman` never gets as far as starting its
CLI/Telnet services, so the `copy` command cannot be driven there (see README, Emulation Verification).
