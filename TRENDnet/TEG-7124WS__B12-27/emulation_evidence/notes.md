# B12-27 emulation evidence — what was run and what was observed

Files: `level1_transcript.txt` (verbatim console/HTTP capture of the full-system run, 563 lines),
`level1_run.jsonl` (the same run as JSON records: boot info, every guest command with rc + output, every HTTP
request/response head), `level2_createimage.txt` (qemu-user run of the vendor tool), `commands.sh` (commands
actually executed). Nothing in these files is edited; the screenshots `image/4_emulation.png` and
`image/5_emulation.png` are rendered from them with `tools/shot/shot.py`.

## Target

- Firmware `TEG-7124WS_FW_1.00.02.zip` (sha256 `d1be3433…5cee4`) → `TEG-7124WS_v1.00.02.imag` → `image/series_vmlinux.bix`
  → LZMA → Linux 3.18.24 kernel + gzip initramfs (cpio, 80,290,304 bytes) → MIPS32r2 big-endian, uClibc 0.9.33.
- QEMU: `qemu-system-mips -M malta -cpu 24Kf -m 512`, kernel `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`
  (Debian 4.19.249-2), initramfs built by the IotAgentQemu harness from the vendor root (read-only) + its `/init`.
  Exact argv: `level1_transcript.txt` line 7 (`qemu argv: …`).
- Daemons (vendor command lines, `rootfs/etc/rc:250-258`): `/bin/ubusd`, `/bin/uhttpd -p 8000 -h /www -u /api -a b -X d`.
  Guest `192.168.0.1:8000` forwarded to `127.0.0.1:46469`.
- Boot: `ReachOK`, qemu boot 9.8 s, `GET /` → 200 (4,222 bytes).

## Forged image

`poc/make_forged_image.py` (output md5: `forged.imag` `51c823805ab963195e6d6046653c0e52`, 21,084,224 bytes;
`forged_series_vmlinux.bix` `15a1d3736c010fb2c67f4056cbce2588`, 21,056,663 bytes). Relative to the vendor image only
the initramfs differs (second cpio archive appended: `/etc/rc` + one `echo` line, `/backdoor_marker.txt`,
`/bin/backdoor.sh`); `filesize`, `Data crc` and `header crc` are recomputed with the same CRC-32 variant the
vendor tool uses (verified against the vendor image).

## Level 1 — results (transcript line numbers)

| Step | Line | Result |
|---|---|---|
| `POST /cgi-bin/data.cgi?image_upload` without credentials | 92 | `401 Unauthorized` (uhttpd JWT gate) |
| `POST /cgi-bin/data.cgi?image_check` without credentials | 101 | `401 Unauthorized` |
| forged: `curl` fetch, `image_upload` | 167 | `{"cgi_res":{"file_name" : "forged.imag","file_size" : 21084224,"errCode": 0,"message":""}}`, `/tmp/Firmware.img` md5 `51c823…` |
| forged: `image_check` | 200 | `{"cgi_res":{"errCode": 0,"message":"1.00.02"}}` |
| forged: upgrade handler started | 211 | `/tmp/Firmware_holding.txt` created |
| forged: staged image | 233, 258 | `/tmp/upgrade/image/series_vmlinux.bix` 21,056,663 bytes, md5 `15a1d373…` = attacker's `.bix` |
| forged: board check / verify script | 262, 265 | `iss_imagecheck.sh 0x60520003` → `0`; `/etc/sophos` does not exist |
| forged with one payload byte flipped: `image_check` | 365 | `{"cgi_res":{"errCode": 4,"message":""}}`, nothing staged |
| genuine vendor image: `image_check` | 492 | `{"cgi_res":{"errCode": 0,"message":"1.00.02"}}`; staged md5 `d54be30305359b806413fc959ea865e8` |

## Things that are emulation fixtures, not vendor behaviour

1. `/tmp/Env_Info.txt` was written by hand with the three lines `Mercury.snos` writes at boot
   (`SERIES_MAGIC:09600001`, `SERIES_NAME:TEG-RTL93xx`, `MAGIC_NUMBER:0x60520003`; strings at `0x23b57ac`–`0x23b5820`),
   because `Mercury.snos` was not started. `/tmp/cgi`, `/tmp/app`, `/tmp/upgrade` were created by hand.
2. `data.cgi` was executed directly as a CGI (same environment variables and stdin `uhttpd` gives it) because
   `uhttpd` requires a Bearer JWT and no admin session could be obtained without `Mercury.snos`, which issues tokens.
3. The images were fetched into the guest from a host HTTP fixture (`127.0.0.1:<port>`, reached as `192.168.0.2:<port>`)
   with the vendor's `/bin/curl` — plaintext HTTP, no credentials.
4. Between cases the upgrade state (`/tmp/Firmware_holding.txt`, `/tmp/upgrade`, `/tmp/Firmware.img`,
   `/tmp/cgi/cgic_progress`) is reset after a 14 s wait, because `cgi_upgrade_handle.sh` holds an upgrade for 12 s;
   without the reset the next upload is refused with `Status: 592 Preparing for Upgrade`.
5. Guest RAM was raised from the harness default (256 MiB) to 512 MiB.

## Level 2 — `qemu-user`

`qemu-mips -L rootfs rootfs/bin/CreateImage -g 09600001 -d forged.imag -o out` → `exit=0`, `file_info.txt` written
(`magic number: 0x09600001`); the same image with one payload byte flipped → `strerror:Invalid argument`, `exit=1`,
no output file. The structural check of the forged `.bix` (header CRC, payload CRC, the two initramfs copies of
`/etc/rc`, the marker files) is in `level2_createimage.txt`.

## Not verified

- The flash write itself (`Mercury.snos` upgrade task → `iss_nand_imageupgrade.sh` → `flash_eraseall` / `nandwrite`
  on `/dev/mtd5`/`mtd6`) and the boot of the forged image: the Malta guest has no MTD partitions and `Mercury.snos`
  was not started. Static evidence for this step: `Mercury.snos` strings `0x2414e34`, `0x24155b0`, `0x22b6300`;
  `iss_nand_imageupgrade.sh` lines 47-49.
- CLI/TFTP and SNMP upgrade paths: static only.
- The hard-coded JWT key in `uhttpd` (`key256` = `0123456789012345678901234567890X`) was read statically and not used.
