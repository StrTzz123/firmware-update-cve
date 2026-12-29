# B13-02 — RMCP/IPMI listener check on top of the Codex full-system boot (report-writing pass, 2026-12-29)

Run on the Tsinghua server (hostname manakaao) directly inside the job's `report_dir`.
Scripts: `poc/emu_vm_ipmi.py` (boot + host-side probe), `poc/rmcp_probe.py` (host side),
`poc/rmcp_probe_guest.go` (in-guest, static ARMv7), `poc/guest-init-goprobe.sh`.
The VM is built exactly like the Codex replay (`emulation_evidence/runtime/zImage`, `busybox.deb`,
`serial.go`, `model.py` logic) with one extra slirp rule `hostfwd=udp:127.0.0.1:<port>-192.168.77.10:623`.
Six boots were made (vm_out, vm_out2, vm_out3, vm_out4, vm_out6, vm_out7 under the deleted `_work/`; a fifth launch was refused by the QEMU pid-file lock because the previous VM was still running); every boot reached
`e-RIC server started.` and had `udp 0.0.0.0:623` listening.

| run | what was tried | observation |
|---|---|---|
| 1 (vm_out) | host ping through the slirp UDP forward, 2 s timeout | no reply at the host; guest `InDatagrams` rises |
| 2 (vm_out2) | same, IANA still in little-endian order | console: `[LAN] ASF: no IANA msg` (`rmcp.c:126`) — the vendor handler sees the forwarded packets |
| 3 (vm_out3) | IANA in network order | console clean; guest `OutDatagrams` 0 → 4 — replies are sent, never delivered back to the host socket |
| 4 (vm_out4) | 25 s timeout | still no reply at the host |
| 5 (vm_out6) | probe moved into the guest (`/lab/rmcpprobe`) | real 28-byte presence pong from `libpp_bmc_lanserv`; Open Session Request treated as IPMI 1.5 (`lan_ipmi15.c:92`) because the probe put a session id in front |
| 6 (vm_out7) | RMCP+ pre-session frame `06 00 ff 07 06 <type> <len>` | frame classified as IPMI 2.0 but dropped: `[LAN] IPMIv20 message with incorrect payload size - ignored` (`lan_ipmi20.c:214`); no RAKP 2 status obtained |

Files here (ANSI colour codes stripped, duplicate serial lines removed, paths abbreviated):

- `console_ipmi_excerpt.txt` — all captured lines before trimming (repeated snapshots included).
- `screenshot_3_source.txt` — the selection rendered into `image/3_emulation.png` (two timeout lines abbreviated).
- `run_vm_ipmi.log`, `netstat_vm_out7.txt`, `host_side_rmcp_probe.txt` — raw outputs of the last run.

Not achieved: a completed RMCP+ Open Session / RAKP exchange, therefore no dynamic statement about
which credentials the factory configuration accepts.
