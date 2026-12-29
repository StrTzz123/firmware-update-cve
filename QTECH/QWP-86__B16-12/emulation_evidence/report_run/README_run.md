# B16-12 — PoC run in QEMU (2026-12-28, 21:23:55–21:26:57 UTC+8)

This directory holds the third of three runs with the scripts in `poc/emu/`. Run 1 never left early boot
(the PoC was started in the foreground by rcS and blocked it); run 2 reached every step but read the vendor
image from a wrong path and saved the HTTP headers together with the shared image. Run 3 is complete and is
what the report cites. The earlier boot records of the first emulation pass are in the parent directory.

| File | Content |
|---|---|
| `run.log` | host side: QEMU command line, pid, curl commands and results, markers, QEMU exit (182.76 s) |
| `console.log` | raw serial console of the guest, including `==POC BEGIN==` … `==POC END==` and the `sysupgrade` stage that follows |
| `http.log` | every curl of the runner with full response (`GET /`, `GET /cgi-bin/luci/`, `GET /` over TLS, `GET /fw_selfupgrade.bin`) |
| `share_http.log`, `share-get.headers` | response headers of the unauthenticated `GET /fw_selfupgrade.bin` (`http_code=200 bytes=16128824`, MD5 equal to the forged image); the 16 MB body itself was not kept |
| `root.http`, `luci.http`, `ports.json`, `qemu.stderr.log` | boot evidence and port mapping of this run |
| `host_checks.log` | host-side look into the forged image (marker files present, trailer differs from the vendor trailer only in the two CRC32 fields) and `fwtool -i/-s` under `qemu-aarch64` |
| `fwtool_qemu_user.log` | vendor `fwtool -q -i` under `qemu-aarch64`: vendor image exit 0, vendor image with one flipped payload byte exit 1, forged image exit 0 |
| `inputs.sha256` | hashes of the vendor image, the forged image and the generic kernel |

The downloaded image (16,128,824 bytes) had SHA-256
`18b6dde3807cb308247d393181df4afcf4abe0065557e02b5477d3fa51298eed`, the same as the forged image built by
`poc/make_forged_image.py`. The initramfs used in this run (SHA-256
`f63e23bc0a5d3aa5f58239b05467a14b690515eebc376ec8b2fdffd9af5af0bf`, 3,320 entries) is rebuilt by
`poc/emu/mkinit.py`; it was not kept.

QEMU was terminated by the runner; no process of this report was left behind.
