#!/usr/bin/env python3
"""B14-04 PoC, Level 1 attempt: boot the vendor rootfs with the IotAgentQemu live harness, i.e. exactly what
tools/emu/emu_boot_probe.py does, but keep the FULL serial console instead of the 2000-byte tail the
harness reports when it aborts on "Kernel panic -".  Also records the qemu-system command line.

usage (run from ~/IotAgentQemu): l1_dump.py <rootfs_dir> <work_dir>
"""
import os
import runpy
import subprocess
import sys
import time

sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
import experiments.mvp_guardrailed_harness.vm_substrate as vs  # noqa: E402

rootfs, work = sys.argv[1], sys.argv[2]
_real_popen = subprocess.Popen


def _popen(cmd, *a, **k):
    if cmd and os.path.basename(str(cmd[0])).startswith("qemu-system"):
        with open(f"{work}/l1_qemu_cmd.txt", "w") as f:
            f.write(" ".join(str(c) for c in cmd) + "\n")
    return _real_popen(cmd, *a, **k)


vs.subprocess.Popen = _popen


def _wait_for_text(self, needle, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if needle in self._serial_rx:
            found = self._serial_rx
            self._serial_rx = ""
            return found
        if "Kernel panic -" in self._serial_rx or "__MVP_BUSD_FAILED__" in self._serial_rx:
            end = time.monotonic() + 4.0
            while time.monotonic() < end:
                try:
                    self._recv_into_buffer(0.5)
                except Exception:
                    break
            raise RuntimeError("Guest boot failed; full serial console:\n" + self._serial_rx[-9000:])
        self._recv_into_buffer(min(1.0, max(0.01, deadline - time.monotonic())))
    raise TimeoutError(f"Timed out waiting for {needle!r}; tail={self._serial_rx[-800:]!r}")


vs.MicroVmSubstrate._wait_for_text = _wait_for_text

sys.argv = ["emu_boot_probe.py", "--rootfs", rootfs, "--probe", "GET /", "--json", f"{work}/l1_probe.json"]
try:
    runpy.run_path("/home/tangzhizhuo/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py", run_name="__main__")
except SystemExit as e:
    print("emu_boot_probe exit code:", e.code)
except Exception as e:  # the harness raises RuntimeError("MicroVM boot failed: ...") from the boot failure
    print("=== emu_boot_probe.py raised:", type(e).__name__)
    print(str(e))
    sys.exit(3)
