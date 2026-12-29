# B09-26 — reproduction material

| File | Purpose |
|---|---|
| `unpack.py` | read-only unpacker (Python standard library): zip -> `nos.img` -> uImage -> kernel Image -> embedded initramfs (`root.cpio`, `rootfs/`) |
| `dis_nos_console.py` | capstone listing of `nos_console` (BE8): `python -I dis_nos_console.py rootfs/nos_console main sig_ctrl dcn_bcm_shell` |
| `nos_lookup.py` | helpers for the 67 MB `nos` ELF: strings by vaddr, symbols, BL callers, function listing |
| `static/` | listings and excerpts rendered in `image/1.png` … `image/3.png` |
| `emu/vm_console_poc.py` | full-system QEMU driver: boots the vendor initramfs and drives the serial console (11 steps) |
| `emu/run1/` | evidence run of 2026-12-29 11:52-11:53 CST: `console.txt` (annotated transcript), `console.raw.log`, `qemu.json` (QEMU argv, hashes, per-step verdicts) |
| `make_shots.py` | builds the five screenshots from `static/` and `emu/run1/console.txt` |

## Rerun (about 80 s, one VM, no network)

```sh
cd <report_dir>
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_09/dcn/DCWS-6028-R2_7.5.3.0\(R0100.0053\).zip   # parentheses must be quoted in a shell
mkdir -p _work
python3 -I poc/unpack.py "$FW" _work/fw                       # -> _work/fw/root.cpio (sha256 436ec456e2c97e75d9786f95c4be5ea0cd7d721b383948cf0c9e42627df467d8)
python3 -I poc/emu/vm_console_poc.py poc/emu/run2 emulation_evidence/virt-be8.uImage _work/fw/root.cpio
python3 -I poc/make_shots.py . _work/fw/rootfs               # re-renders image/*.png from the run in poc/emu/run1
rm -rf _work poc/emu/run2
```

`emulation_evidence/virt-be8.uImage` is the Linux 6.6.90 ARMv7 BE8 kernel built by the earlier
emulation pass (config and build recipe in `emulation_evidence/`); the vendor 3.6.5 kernel cannot
boot on QEMU. The guest gets no network device. The lab stand-ins (driver node, `/etc/passwd` line,
`inetd` on tcp/8686 and tcp/8989) are typed at the guest console by the driver and are labelled as
such in the transcript; no vendor file is patched.
