# Emulation evidence (B13-30, Tenda AC15 V15.03.1.17)

- `vm_run.py` — driver used for the runs quoted in the report. It boots the vendor rootfs with the
  IotAgentQemu live harness (`FamilyLiveRuntime`, `qemu-system-arm -M virt`, kernel 6.1.0-50-armmp).
  Stages: `login2` (web probes + interactive telnet logins on the serial console), `inject2`
  (adds `-netdev socket,id=n1,listen=127.0.0.1:47311 -device virtio-net-device,netdev=n1` and injects raw
  Ethernet frames from the host) and `tenda` (daemon started, no frames injected). Usage:
  `vm_run.py <rootfs> <logdir> <stage> <work_dir>`.
- `tenda_probe.c` — freestanding ARM probe built for the first attempt (frames on a guest interface);
  the final evidence was produced with the host-side `-netdev socket` injection instead.
- `log_login2.json`, `log_inject2.json`, `log_tenda_no_frame_timeout.json` — raw event logs of the runs
  (HTTP responses, guest console output, telnet transcripts, injected/received frames).
- `shots/*.json` — the exact text rendered into `image/*.png` by `tools/shot/shot.py`.
