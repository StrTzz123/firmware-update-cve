# PoC — B09-22 Beward DS07P-LP 3.1.0.0.4.27: unsigned `.udx` firmware update

Everything here was run on the Tsinghua server against the **unmodified** vendor daemon `/usr/ix3000`
(sha256 `58d5906a691e81daee937d0115eaf7583ae169925f63df7e3c12edbefec89469`) inside one `qemu-system-arm` VM.
The payload is harmless (it prints marker lines).

## Reproduce (about one minute, one VM, nothing outside 127.0.0.1)

```sh
cd ~/FirmwareUpdateAudit/cve_reports/Beward/DS07P-LP__B09-22
bash poc/emu/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_09/beward/DS07P-LP_3.1.0.0.4.27.zip /tmp/b09-22-new-dir
```

`/tmp/b09-22-new-dir` must not exist. The script unpacks the ZIP and the three `.udx` tables, downloads the five
pinned Debian armel packages, builds the guest initramfs, forges the three packages, boots the VM, sends the requests
and stores the raw evidence in `<work>/run/` (`probes.txt`, `console.log`, `qemu.log`, `summary.json`).
`python3 poc/make_evidence.py --run <run> --ix3000 <unpacked usr/ix3000> --udx <dir with the vendor .udx> --pkgs <dir with poc*.udx> --fw <zip>`
(conda env `iotverify` + `node`) regenerates `evidence/` and `../image/*.png`.

## Files

| File | Purpose |
|---|---|
| `forge_udx.py` | builds a `.udx` from scratch (header/trailer cloned from the vendor `part1.udx`) and replays the device-side checks (`check`), dumps headers (`dump`) |
| `poc.udx` | the forged package that was accepted: 1515 bytes, sha256 `85dffcb5fea65ac88cd158f71c5dcf427b95919cc75223d7073c6e26311b580b` |
| `payload/run_once.sh`, `payload/note.txt` | the two records of the package (`run_once.sh`, `/tmp/b09_22_written_by_udx`) |
| `unpack_udx.py` | safe extractor of the `.udx` tables (from the Codex run) |
| `emu/reproduce.sh`, `emu/fetch_runtime.sh`, `emu/build_initramfs.sh`, `emu/guest-init.sh` | lab build: vendor files + Debian armel userland + lab init |
| `emu/run_poc.py`, `emu/vmlib.py`, `emu/guest_cmds.txt` | driver: boots QEMU, HTTP Digest client, uploads, operator shell, power-off |
| `disasm_ix3000.py`, `elf_plt.py`, `elf_strings.py`, `elf_cgitable.py`, `xref_calls.py`, `xref_string.py` | static analysis helpers (capstone) |
| `evidence/` | raw outputs of the accepted run and the static listings (see below) |

## What the run shows (`evidence/probes.txt`, `evidence/console_excerpt.txt`)

1. `GET /` without credentials → `401` + Digest challenge (the web server of `ix3000`, `IPCamera-Webs/2.5.0`).
2. `POST /cgi-bin/upgrade_cgi` with the PoC and no credentials → `401` (`invalid auth '' ''`).
3. Digest `admin`/`admin` → `302` (`userLevel = 3`); the factory-default account is the one `ix3000` writes into an
   empty configuration at start-up (`strings /config/param/myparams`).
4. `poc_bad_len.udx` (`hdr[0x14]` = 99999) → `Request failed: The upgrade file is not correct!` (`Invalid firmware file length 1515(99999)`).
5. `poc_bad_magic.udx` (`hdr[0x00]` = 0x12345679) → same response (`invalid header flags 12345679 12345678`).
6. `poc.udx` → `OK,Device is rebooting / Filename = poc.udx / Size = 1515 bytes`; device log `SS_NETMAIN_WriteFileToFlash:
   /tmp/run_once.sh nWriteLen=785`, then the payload output `Uid: 0 0 0 0 uid=0(root) gid=0(root)`.

## Lab notes

- The vendor ZIP is a file-level upgrade package (no init, libc or shell), and the vendor kernel does not start on the
  QEMU `virt` machine; the guest is therefore the vendor files plus a Debian armel userland and `guest-init.sh`
  (not vendor software). `/usr/ix3000` is started unmodified.
- No MTD partitions and no Hisilicon drivers in the VM: the `uImage` / `rootfs.part` flash paths were not exercised.
- The daemon reboots the device right after a successful update, so the payload's own output (inherited console) is
  the evidence of execution; the operator shell (`nc -ll -p 2222 -e /bin/sh`, hostfwd to 127.0.0.1 only) is used
  before the upload only.
- `virtio-console` ports did not show up as `/dev/vport*` in this guest (Debian `virtio_console.ko`), hence the TCP
  operator channel.
