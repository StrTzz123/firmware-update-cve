# PoC run records (GLM report job, 2026-12-29)

These are the unedited outputs of the full-system QEMU PoC runs made for `README.md` → "Emulation Verification".
They extend the base lab of the Codex pass (`../README_run.md`, which only reached the login prompt of GoAhead).

| Path | Content |
|---|---|
| `upload/` | Web upload PoC (`poc/emu/poc_launch.py upload`): `transcript.txt` = every HTTP request and the vendor's response plus the guest-side observation and the vendor console excerpt at the end; `observer.log` = second serial port (lab device model + observer); `console.log` = vendor stdout/stderr on the first serial port; `guest.log` = raw second serial port with periodic snapshots; `run.json` = machine-readable steps, final status, MD5 verdicts; `qemu.argv`; `lab-early.sh` = the initramfs entry script |
| `live/` | LiveUpdate PoC (`poc_launch.py live`): same files. The attacker's HTTP server runs inside the offline VM (`restrict=on`) on 192.168.1.239:8080 |
| `static/` | `verify_static.txt` (output of `poc/verify_static.py`: 50 checks) and the annotated capstone listings of `bin/goahead` used for `image/1.png` and `image/2.png` |
| `useragent-crash/console-excerpt.txt` | Kernel log of an earlier lab run of this job: a request without `User-Agent` made `goahead` fault at address 0 (`ra = 0041d548`) |
| `extract.log`, `vendor-hashes.txt`, `build-and-forge.log` | Unpacking of the sample (hashes of the vendor files), build of the lab helpers, `poc/forge.py` output |

Guest web port: `192.168.1.239:81`, forwarded to a loopback port of the server; the HTTP client connects to
`127.0.0.1` only.  `[lab]` lines come from the `LD_PRELOAD` device model, `[watch]` lines from the observer,
`[vendor console]` lines from the unmodified vendor daemons.
