# Raw logs of the full-system PoC run (2026-12-28, Tsinghua server)

Produced by `poc/emu_upgraded_login.py` (driver) and `poc/emu_login_check.py` (Unicorn); the report's
`image/3_emulation.png` and `image/4_emulation.png` are renderings of these files via `poc/make_shots.py`.

| File | Content |
| --- | --- |
| `qemu.cmd` | exact qemu-system-arm command line of the PoC run (host port in `hostfwd` is the one used) |
| `shim.txt` | SHA-256 of the pristine `busybox`, the two patched functions (hardware init only), SHA-256 of the emulation copy |
| `transcript.txt` | host side: every packet sent, the daemon's 32-byte replies (hex) and the daemon's console lines per test (test1-test6) |
| `console.log` | raw guest serial console of the run (kernel, lab init, daemon stdout, shell); ANSI escapes present |
| `guest_evidence.txt` | `uname -m`, `netstat -lnt`, `ps | grep upgraded`, `/proc/net/tcp` collected in the guest after the tests |
| `unicorn_login.txt` | function-level emulation of the unmodified binary (credential check from VA 0x136394) |
| `unicorn_busybox.sha256` | hash of the binary used for the Unicorn run (identical to the squashfs content) |
| `control_no_shim/` | control boot with the fully unmodified `busybox` (`--no-shim`): the daemon exits in `ResInit`, no listener |

The scratch directory `_work/` (package extraction, initramfs, QEMU pid file) was deleted after the run.
