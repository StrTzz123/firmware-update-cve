# B08-18 PoC

* `mkpoc.py <vendor tar.gz> <out dir>` — builds `poc.tar.gz` from the genuine Dinstar package. Only
  `rc.start` changes (four lines after the shebang that append a marker to
  `/backup/apps/poc_marker.txt` as root); the other 71 members and the XML manifest stay
  byte-identical. The ldf header length (+0x00) and CRC-16/XMODEM (+0x18) are re-stamped.
  Result: sha256 `b5449d5aa0e2a110b5d264ddd859855398f6cead7a989d27c54b4efce468cd70` (5,459,936 bytes).
* On the device: log in to the web UI, post it as `PackageFile` together with the session
  `csrfToken` to `/goform/HttpPackageUpload` (name must end in `.tar.gz`), wait for `upgrade_succ`
  on `/UpgradeStatus.htm`, reboot. `poc_upload.py` does these HTTP steps against an emulated device
  (it stopped at the login in this lab, see `emu/http.log`).

## emu/ — full-system QEMU lab (scripts + captured evidence)

| File | Purpose |
|---|---|
| `build_lab.sh`, `prep_lab.sh` | rebuild the vendor tree from the package + Debian runtime pieces, stand-ins, disk images (same procedure as `../emulation_evidence/README_run.md`) |
| `unzipapp.c` (in `poc/`) | stand-in for the baseline `/flash/apps/unzipapp` / `checkldf`: header product word + CRC-16 check only |
| `guest-init.sh` | lab init (rdinit): mounts the three disks, board `/proc` stand-ins, starts the vendor `/flash/etc/rc.start`; TCP 5555 lab shell |
| `vm.py` | `start` / `stop` / `ctl` / `tail` of the single QEMU guest |
| `push_and_stage.py` | pushes `poc.tar.gz` over the lab shell and writes the two staging files with the vendor's commands |
| `qemu_command_line.txt`, `versions.txt` | exact QEMU invocation, versions and hashes |
| `console_full.log` | full guest serial console of the three boots (1173 lines) |
| `console_boot2_upgrade.log` | filtered excerpt used for `image/4_emulation.png` |
| `stage.log`, `boot3_check.log` | lab-shell transcripts used for `image/5_emulation.png` |
| `http.log`, `poc_upload.log` | HTTPS transcript of the login/upload attempt |
| `mkpoc.log`, `disasm_http_upload_save.txt` | package hashes, annotated disassembly |

Sequence used: `vm.py start` (boot #1) → `push_and_stage.py` → `vm.py ctl <run> "sync; reboot -f"`
(boot #2: vendor `startapp.sh` installs the package and reboots itself) → boot #3 (attacker
`rc.start` runs as root).
