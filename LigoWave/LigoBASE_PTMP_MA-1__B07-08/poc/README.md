# B07-08 — LigoWave LigoBASE PTMP (MA-1) v7.55: unauthenticated factoryd TCP/7777

| File | Purpose |
|---|---|
| `factoryd_7777_poc.py` | PoC client: plain TCP to port 7777, no credentials. `id`, version, parent process, marker file, `WPUT` frame, `/usr/sbin/fwupdate` via the shell fallback, framed built-in `WCMD upgrade`. `--host <ip> --port <port> [--transcript file]` |
| `extract_ubi.py` | uImage (64-byte header) → UBI (PEB 131072) → UBIFS `rootfs` with ubi-reader; `-k` keeps the rwx bits, no chown. `python3 -I extract_ubi.py <image> <out_dir>` |
| `emu/reproduce.sh` | Everything in QEMU: `bash poc/emu/reproduce.sh <image> <scratch_dir>` (about 1 minute; one VM, terminated at the end) |
| `emu/runpoc.py`, `emu/mkinitrd.py`, `emu/guest/*` | Boot driver, initramfs packer and guest-side lab scripts (`init`, `prepare`, `observe`) |
| `emu/poc_transcript.txt`, `emu/console.log`, `emu/qemu-command.txt`, `emu/run.json` | Raw evidence of the final run used in the report (guest serial console, client transcript, QEMU command line) |
| `emu/nc_transcript.txt` | One-line netcat check (`id`, version) |
| `static/dis.py`, `static/plt.py` | Capstone disassembly helper (`range`, `strings`, `xref`, `plist`) and PLT resolver used to re-verify the addresses |
| `static/utilbox_0x*.txt` | Annotated listings of the code shown in the screenshots (unfiltered) |
| `static/xref_crypto_exec.txt` | Call sites of `RSA_verify`, `d2i_RSA_PUBKEY_bio`, `execv`, `execve` in `utilbox` |

Protocol summary (addresses are virtual addresses of `/usr/sbin/utilbox`, sha256 `860fdd17…`):

* any chunk without a binary magic word → `popen(text, "r")` at `0xfb84`, stdout returned, then `$END`
* `"WPUT" | u32 | name[64] | u32 size | data` → file write as root (`0xfd14`); data starts at offset 76
* `"WCMD" | u32 len | text` → built-ins `exit-status load upgrade reboot continue save` (`0xfbcc`–`0xfc58`);
  `upgrade` ends up in `popen("/usr/sbin/fwupdate", "r")` at `0xf2e4` and the listener exits afterwards

Only run against an emulator or a device you own.

`static/make_shots.py` is the script that rendered the five report screenshots with `tools/shot/shot.py`;
it expects the scratch layout of `emu/reproduce.sh` (`_work/extract/perm/1411711966/rootfs`,
`_work/lst/`, `_work/emu/run4`) and is kept as a record, not as a stand-alone tool.
