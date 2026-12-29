# B08-03 — PoC emulation runs (added 2026-12-29, 06:34–06:52 CST, server manakaao)

The files `README_run.md`, `commands.sh`, `boot.*`, `full/`, `stock/`, `layout.*`, … are the boot record of the
earlier Codex pass (02:33–02:42). The files below are the PoC runs of the CVE-report pass; same lab recipe
(ARM virt, Debian armmp kernel, vendor rootfs as initramfs, vendor `/sbin/init`, host-facing NIC renamed `br0`,
`restrict=on` network) driven by `poc/emu/launch.py` instead of `harness-qemu.sh`.

| File | Content |
|---|---|
| `run2-gate/` | raw logs of the gate run: `poc.log` (guest PoC script on virtio-serial port `lab.poc`), `console.log` (serial; vendor `[fw.sh]`/`[up.sh]` Debug lines between `[lab-poc] BEGIN/END` markers), `diag.log` (guest snapshots), `http-first.raw`, `run.log`, `qemu.argv`, `ports.json` |
| `run4-ota/` | raw logs of the OTA run (same set) |
| `poc_gate_transcript.txt` | `run2-gate/poc.log` merged with the vendor console lines of each call, dd "records" lines dropped, blanks collapsed (`poc/emu/make_transcripts.py … gate`) |
| `poc_ota_transcript.txt` | section 5 of `run4-ota/poc.log` with the same merging; runs of ≥3 consecutive lines with the same 30-character prefix (download progress, "Uptime" waits) folded to first + "[… k more lines …]" + last, empty `[fwupd]` lines and two fragments that fwupd and the fwcc child wrote into one pipe at the same time dropped |
| `poc_ota_keylines.txt` | line-numbered excerpt of the previous file used for `image/5_emulation.png` |
| `poc_gate_hl.json`, `poc_ota_hl.json` | line numbers boxed in the two screenshots |

Result: `fwcc verify_signature` → exit 2 (`Checksum Error`) for the tampered image with the stock trailer
checksum, exit 0 (`verify_linksys_header: success`) for the re-stamped one; `/usr/sbin/update` reaches
`Erasing kernel and rootfs partitions` / `Writing kernel and rootfs image` with the forged image; the vendor
`fwupd -m 2 -u http://127.0.0.1:8090 -d` gets its instructions from the fake update server (`nc -ll -p 8090
-e /lab/www/serve.sh`), downloads the forged image (59,637,760 bytes), logs `Image verification succeeded (1)`
and enters `Flashing..`. Nothing was written to flash: the VM has no MTD device and no U-Boot environment.

Not kept: run1 (PoC script defects: second open of the serial port, write to the read-only ramfs) and run3
(fake server on port 8080, which the firmware's lighttpd already binds — fwupd's request got a lighttpd 404,
which its JSON parser accepted without an error). Neither produced evidence used in the report.
