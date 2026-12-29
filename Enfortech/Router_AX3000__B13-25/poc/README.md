# PoC files — Enfortech Router AX3000 (B13-25)

- `inspect_header.py` — read-only header check of an update package (flag `hdr[0xE4]`, section table, header CRC, package CRC, signature slot).
- `evidence_header_check.txt` — captured output of the script on the official image.
- `make_poc_images.py` — builds the crafted packages from the official header (inert marker payloads):
  `python3 make_poc_images.py <official.bin> <out_dir> [<rootfs>/usr/lib/libhi_encrypt.so]`
- `emu/` — qemu-arm harness, environment shim, build/run notes and captured logs (see `emu/README.md`).

The crafted packages are not stored here; `make_poc_images.py` regenerates them.
