# poc/ — B07-13 BrightSign BOS 8.2.75 (impala)

All scripts use the Python standard library only. Nothing here touches a real device.

| File | Purpose |
|---|---|
| `make_poc_disk.py` | Builds the test packages from the original release: `poc_stripped.bsfw` (release truncated before the `sig_1` header, i.e. without `sig_1`/`sig_1v`) and, with `--disk`, the raw image `[poc_stripped.bsfw \| 4096-B pad \| original release]`. Also re-derives the release's `hash_sha256` member. |
| `emu_b07_13.py` | Host driver: boots the unpacked vendor rootfs in full-system QEMU through the IotAgentQemu harness (`FamilyLiveRuntime`), adds `restrict=on` to the user network and attaches the package image as a read-only virtio-blk disk, then runs the guest steps and logs everything (`--json`, `--transcript`). |
| `guest_emu.sh` | Guest-side script (injected at boot): `setup` loads `nandsim` (2 KiB page) and installs the `/proc/boardid` + `/proc/mtd` mirror; `case <label> <secure-keys> <stripped\|genuine>` copies the package into a scan directory and runs `check-for-update --ignore-version --scan`. |
| `cfu_disasm.py` | Capstone helper used for the static evidence (`region`, `str`, `xref`). |
| `logs/` | Real captured output: serial-console transcripts of the two QEMU runs (`emulation_run2_S1_S0_G1.txt`, `emulation_run3_S0_installer.txt`), the verbatim excerpt used for the screenshot (`emulation_summary.txt`), host metadata incl. the QEMU command line (`emulation_hosts.json`), the guest step lists and the disassembly listings. |

## Reproduce

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=<scratch dir>            # any dir; the QEMU work dir must be a SHORT path (AF_UNIX 108-byte limit), e.g. /tmp/b0713vm/r4
# 1) unpack (read-only): ar members -> unsquashfs -d $W/rootfs <(member v_im_rootfs); $W/fw/{applyfw.sh,...}
# 2) kernel module for the guest kernel: nandsim.ko from Debian linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
#    (sha256 ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a; nandsim.ko b238b8b077fb...252c)
python3 poc/make_poc_disk.py <impala-8.2.75-update.bsfw> $W --disk
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python <report_dir>/poc/emu_b07_13.py --rootfs $W/rootfs --kmod $W/nandsim.ko \
    --guest-script <report_dir>/poc/guest_emu.sh --extra-drive $W/poc_disk.img --work-dir /tmp/b0713vm/r4 \
    --log $W/run.json --transcript $W/run.txt --script <report_dir>/poc/logs/guest_steps_run2.json
```

`guest_steps_run2.json` runs S1, S0, G1 (about 50 s per case: the updater hashes the 137 MB package under TCG).
Expected: S1 `Firmware update lacks valid signature`; S0 `Allowing unsigned firmware update since this device is
insecure.` + `Applying update via fork+exec`; G1 `Applying update via fork+exec`.

Notes:
- `check-for-update` needs a NAND partition named `flash0.devid` with a 2048-byte write size (its device-data
  code asserts `GetWriteSize()==BLOCK_SIZE`); the default `nandsim` (512-byte pages) aborts with
  `LHS=512 RHS=2048`, hence `id_bytes=0x98,0xda,0x90,0x15,0x76`.
- The package disk is found by size because the kernel may enumerate it as `/dev/vda` or `/dev/vdb`.
- `guest_steps_run3.json` adds `sha256sum /var/run/apply-firmware-update.sh` (expect `7ac93dc8…1962a`).
