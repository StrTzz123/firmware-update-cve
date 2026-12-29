# B04-18 — PBI 3800D (38DR003F): PoC, emulation scripts and evidence

Firmware: `downloads/batch_04/pbi/38DR003F.zip`, sha256
`9703b6f9994c8581f798da52147f29d22dcb6f5293685b581b858078bd2ec3e5`. Nothing here modifies the
firmware file; all vendor binaries and configuration files are used unmodified.

## PoC against the web interface — `poc_web.py`

```sh
python3 -I poc/poc_web.py http://<device>:80 --user root --password 12345     # add --no-write to stop after step 3
```

1. `GET /.passwd` — Basic-auth user file from the DocumentRoot, no login (expected 200).
2. The DES-crypt hash is compared with the candidate password (needs the Python `crypt` module, ≤ 3.12).
3. `POST /cgi-bin/upgrade.cgi` with a traversal filename, no credentials — expected 401.
4. The same POST with `Authorization: Basic root:12345` and
   `filename="../../../usr/local/apache/htdocs/poc_b04_18_<random>.html"` — expected 200.
5. `GET /poc_b04_18_<random>.html` without credentials — expected 200 with the uploaded marker.

Exit code 0 only when every step behaves as listed. The raw HTTP requests of the emulation run are
in `evidence/level1/` (`*.raw` = status line, headers and body exactly as received;
`body_traversal.multipart` is the request body of the traversal POST).

## Reproduce the emulation — `emu/reproduce.sh <scratch_dir>`

```sh
bash poc/emu/reproduce.sh "$PWD/_work"      # ~2 min; writes only <scratch_dir>; one QEMU VM at a time
python3 -I poc/make_shots.py <report_dir>    # re-renders image/*.png from poc/evidence/
```

* `emu/build_guest.sh` + `emu/guest-init` — **Level 1** guest: TuxBoot SH4 `zImage` and Debian SH-4
  BusyBox/libs (from `emulation_evidence/runtime/`, sha256-checked) plus the unmodified Apache tree of
  `target.tgz`. The init mirrors `config/rcS` lines 9-14 and 34 (tmpfs `/var`, `/var/ftp/pub` 777,
  `/var/password`, `httpd` started as root) and restores the tar-recorded owner `nobody:nobody`.
* `emu/run_vm.py` — boots `qemu-system-sh4 -M r2d` once, forwards guest `10.10.70.48:80` to a free
  loopback port, sends the nine requests of `curl.command` and then runs `poc_web.py`, saves every raw
  response, the serial console and the file-system listing the guest prints after the requests
  (`fs-evidence.txt`), and always terminates QEMU.
* `emu/l2_unsigned_update.sh` + `emu/xh.go` — **Level 2** `qemu-sh4` user mode: a bubblewrap jail with
  the byte-identical vendor `forceupgrade` script as `/bin/forceupgrade`, uid 0 inside the user
  namespace, and a crafted unsigned `/var/ftp/pub/target.tgz` whose `target/main/forceupgrade` is an
  attacker script. `xh` is a static x86-64 trampoline: the host has no `binfmt_misc` and `qemu-sh4`
  10.2.1 does not re-enter itself on a guest `execve`, so every executable name the scripts use is a
  symlink to `xh`, which starts `qemu-sh4` on the only guest ELF (`/emu/real/bin/busybox`).
  Lab adaptations: the stand-in BusyBox `tar` has no transparent gzip detection, so the lab package is
  an uncompressed tar named `target.tgz`; `--proc` is refused on this host, `/proc` is bind-mounted
  read-only.

## Evidence (`evidence/`)

| File | Content |
|---|---|
| `level1/qemu.command`, `curl.command`, `result.json` | exact QEMU and curl command lines, run of 2026-12-28 20:18 UTC (port 40035) |
| `level1/01…09_*.raw` | raw responses: `/.passwd` and `/.oem-passwd` (200), traversal POST without / with wrong credentials (401), control upload and traversal POST with `root:12345` (200), read-back of the written file (200) |
| `level1/fs-evidence.txt`, `console.log` | guest listing after the requests (files and owners), boot log with the sha256 of the vendor files and the httpd processes |
| `level1/poc_web.log` | output of `poc_web.py` against the guest, exit code 0 |
| `level2/l2_unsigned_update.log` | vendor `forceupgrade` executing the package-supplied script |
| `static/httpd.conf`, `upgrade.sh`, `forceupgrade.sh`, `master_upgrade.sh` | verbatim vendor files cited in the report (the `.sh` names are the archive members `target/upgrade` and `target/main/*`) |
| `static/upgrade.cgi.uploadFile.dis` | capstone SH-4 listing of `uploadFile` (line N = address in column 1) |
| `static/dictcheck.txt`, `vendor_doc_credentials.txt` | DES-crypt dictionary check of `.passwd` (→ `12345`); the same credential in the vendor's upgrade note |
| `static/uimage_header.txt`, `sha256_and_listing.txt`, `versionc_qemu_sh4.txt` | kernel uImage CRC fields, archive listing and hashes, `versionc` exit code under `qemu-sh4` |
| `shots/*.json` | `shot.py` specs of `image/*.png` |
| `sha256sums.txt` | hashes of the raw evidence files |

A first Level-1 attempt used `../../` (two levels) and produced `404` for the written file because
`/var/ftp/pub/../../usr/...` resolves to the non-existent `/var/usr/...`; the PoC uses `../../../`.
