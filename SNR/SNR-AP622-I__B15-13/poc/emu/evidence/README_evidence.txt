Raw captures of the full-system QEMU run used in the report (run started 2026-12-29T01:51:31+0800 start).
Guest: qemu-system-aarch64 -M virt, Debian 6.1.0-50-arm64 kernel, unmodified vendor rootfs as initramfs.

guest_ttyAMA1.log     guest serial port 2: output of the PoC driver poc/emu/poc.sh (sections A-E)
console_ttyAMA0.log   guest serial port 1 (/dev/console): kernel log and the vendor upgrader stage-2 output
ssh.txt, ssh_cmd.txt  host side: SSH login over the forwarded port with the factory password (SSH_ASKPASS prints "Admin")
attacker_https.log    host side (same network namespace): fake update server, self-signed CN=data.nag.ru, port 8443
qemu.cmd, timing.txt, ssh_port.txt  exact QEMU command line and run timing
transcript_1.txt, transcript_2.txt  excerpts used for image/4_emulation.png and image/5_emulation.png
host_artifacts.txt    host-side (static / qemu-user) evidence for the PoC images
