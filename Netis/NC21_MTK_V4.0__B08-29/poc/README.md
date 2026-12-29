# PoC and evidence — Netis NC21 (MTK V4.0), B08-29

Everything here was produced on the server from the vendor image
`Netis(NC21)-MTK-V4.0.261030.094944.bin` (sha256 `aa97e91f…7333d6`). No real device or network was touched.

| File | Purpose |
|---|---|
| `build_crafted_firmware.sh` | unpacks the image, adds `etc/uci-defaults/99-cve-poc-marker`, repacks the squashfs, pads to `0xA40000`, stamps it with the vendor `fwtool -I` |
| `craft_firmware.py` | the script actually used for the recorded run (also builds the negative controls: trailer kept / JSON edited / no metadata) |
| `takeover_and_upload.sh` | zero-token `routerd.passwd_set` → `session login` → `session access` → `POST /cgi-bin/upgrade` |
| `verify_layout.py`, `tail_inspect.py` | re-derive the image layout and dump the metadata/trailer block |
| `fwtool_probe.py`, `fwtool_probe2.py` | qemu-user experiments on the vendor `fwtool` (`-i` / `-I`) |
| `emu/emu_verify3.py`, `emu/vm_session.py` | full-system QEMU driver (phases A = image checks + ubus/ACL, B = end-to-end upload, C = `initialized=1` state) |
| `emu/guest_steps/*.sh` | the shell steps the driver executes inside the guest |
| `evidence/transcript_A_ubus_acl.txt` | raw transcript, phase A |
| `evidence/transcript_B_end_to_end_upload.txt` | raw transcript, phase B (upload accepted: `result: [0]`) |
| `evidence/transcript_C_initialized_state.txt` | raw transcript, phase C |
| `evidence/qemu-user_fwtool_probe*.txt` | raw output of the `fwtool` experiments |
| `evidence/image_layout.txt`, `evidence/image_tail_inspect.txt` | raw output of the layout scripts |

Run the emulator driver from `~/IotAgentQemu` with
`PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH`:
`~/.conda/envs/iotverify/bin/python emu_verify3.py <rootfs> <share_dir> <transcript> <out.json> A|B|C`.
`<share_dir>` must hold `official.bin` (copy of the vendor image), `crafted_fwtool.bin`, `restamped.bin`,
`crafted_full.bin`, `no_metadata.bin` (see `craft_firmware.py` and `build_crafted_firmware.sh`).

Guest-side transcript lines are the raw serial-console capture; the console echoes and wraps typed
commands, so a few fragment lines (e.g. a lone `h` after a `$ sh …` line) are tty echo artefacts.
