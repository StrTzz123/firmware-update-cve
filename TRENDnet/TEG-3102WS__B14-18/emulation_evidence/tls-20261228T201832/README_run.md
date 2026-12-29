# TLS run — B14-18 TRENDnet TEG-3102WS fw v1.00.14 (2026-12-28 20:18:32–20:19:16 CST, host manakaao)

Supplements the baseline run described in `../README_run.md` (HTTP only). Purpose: dynamic evidence for the
hard-coded `*.trendnet.com` key. Everything here was captured by `poc/emu_tls_run.py`, `poc/static_keycheck.py`
and `poc/qemu_user_keymatch.sh` (one VM, quit through the QEMU monitor, exit 0).

| File | Content |
| --- | --- |
| `qemu.cmd` | exact QEMU command line (paths relative to the report directory) |
| `run.log` | every host command with exit code, in order |
| `console.log` | raw guest serial output (kernel + vendor rc + `[B14:*]` helper markers) |
| `guest_https_enable.txt` | `[B14:configured]…[B14:done]` part of the console: `ls -l`/`md5sum` of the key files, `netstat` before, vendor script, `ps` + `netstat` after (`guest_https_enable.clean.txt` = ANSI colour codes stripped) |
| `device_http_index.txt`, `device_https_index.txt` | `curl -i` answers of the switch on :80 and :443 |
| `device_s_client.txt`, `served_cert.pem`, `served_cert_info.txt` | TLS handshake with the switch, leaf certificate as served, its fields/fingerprint |
| `mitm_proxy.log`, `victim_via_mitm_index.txt`, `mitm_s_client.txt` | MITM proxy (firmware key only): decrypted request lines, page returned to the victim, certificate seen at the MITM endpoint |
| `summary.json` | machine-readable result (`served_equals_firmware_cert`, `https_body_equals_firmware_www_index`, `mitm_body_equals_firmware_www_index`, `mitm_served_equals_firmware_cert` all true) |
| `static_keycheck.txt` | static verification output (`poc/static_keycheck.py`) |
| `qemu_user_vendor_openssl.txt` | vendor `/bin/openssl` under `qemu-mips` |
| `host_tls_summary.txt` | verbatim excerpts of the files above as assembled for `image/5_emulation.png` |
| `attacker_s_server.txt` | standalone attacker endpoint: host `openssl s_server -cert device.crt -key device.key -WWW` on 127.0.0.1:44503 (20:28 CST, outside the VM run) presents `CN=*.trendnet.com`, SHA-256 `61:7F:B9:55…:62` |

Method: vendor CPIO verbatim (sha256 `0d9c673b8dba7c2df742d86359450fbc8c351ab83557e330e450d78c045e2e73`) + add-on
`/b14/init` (NIC drivers, `ifconfig eth0 10.0.2.15`, then `exec /init`); 20 s after the network is up the helper runs
`/bin/uhttpd_process_change.sh http_secure Enable`. Limits: vendor kernel not usable (Debian 4.19 Malta kernel),
`Mercury.snos` segfaults (no switch hardware), login/API/upload not exercised, HTTPS not enabled by default at boot.
Network: `-netdev user,restrict=on`, only 127.0.0.1:57415→80 and 127.0.0.1:49039→443 forwarded.
