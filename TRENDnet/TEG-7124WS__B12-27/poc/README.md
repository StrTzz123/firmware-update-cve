# B12-27 PoC — forging a TEG-7124WS firmware image

| File | Purpose |
|---|---|
| `make_forged_image.py` | Rebuilds `TEG-7124WS_v1.00.02.imag` with a backdoored initramfs and recomputes the two CRC-32 values the device checks. Usage: `python3 make_forged_image.py <vendor.imag> <out_dir>` → `forged.imag`, `forged_series_vmlinux.bix`. |
| `emu_web_poc.py` | Full-system QEMU driver (IotAgentQemu `FamilyLiveRuntime`, mipseb malta). Boots the extracted rootfs, starts `ubusd` + `uhttpd` with the vendor command lines, shows the 401 for unauthenticated CGI requests, then runs the real `data.cgi` (`image_upload`, `image_check`) on the genuine, forged and CRC-broken images. Needs `--rootfs --work --forged --vendor-imag --log`. |
| `data_cgi_image_check.asm` | Capstone disassembly of `www/cgi-bin/data.cgi` `0x404600`–`0x404b40` (MIPS32 BE, vaddr = file offset + `0x400000`) with the string operands annotated. Line numbers are the ones quoted in the report screenshots. |
| `CreateImage_check_file_crc32.asm` | Capstone disassembly of `bin/CreateImage` `check_file_crc32()` `0x403840`–`0x403b94`. |

Image CRC rules (both verified on the vendor image):

```
hdr[0x18] = crc32_raw0(payload)                       # poly 0xEDB88320, init 0, no final XOR
hdr[0x04] = crc32_raw0(header with hdr[0x04] = 0)      # header = first 64 bytes
```
