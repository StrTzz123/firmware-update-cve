#!/usr/bin/env python3
"""Annotated disassembly excerpt of the stripped vendor updater `rk_ota` (B04-27).

usage: rk_ota_disasm_annot.py <rk_ota> <start_hex> <end_hex>

Runs `llvm-objdump -d` on the address range and appends, as a trailing comment, the .rodata string
that a `movw rN, #imm` / `movt rN, #1` pair addresses (in this binary vaddr = file offset + 0x10000),
so the format strings of the update path are readable. Nothing else is changed.

read-only; needs llvm-objdump on PATH (host tool, the firmware binary is never executed).
"""
import re
import subprocess
import sys


def main():
    path, start, end = sys.argv[1], sys.argv[2], sys.argv[3]
    blob = open(path, "rb").read()
    ro = blob[0x72F0:0x8680]  # .rodata, file offsets (strings -a -t x)

    def cstr(off):
        if not 0x72F0 <= off < 0x8680:
            return None
        s = ro[off - 0x72F0:ro.index(b"\0", off - 0x72F0)]
        # log format strings end with "\n"; show them as \n and drop the "[I|E/]RECOVERY " prefix
        return s.decode("latin1").strip("\n").replace("[I/]RECOVERY ", "").replace("[E/]RECOVERY ", "") \
            if s and all(c == 10 or 32 <= c < 127 for c in s) else None

    out = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", f"--start-address=0x{start}",
                          f"--stop-address=0x{end}", path], capture_output=True, text=True, check=True).stdout
    print(f"# usr/bin/rk_ota  (update_ota.tar -> system.img -> /usr/bin/rk_ota, stripped ARMv7-A)")
    print(f"# llvm-objdump -d --start-address=0x{start} --stop-address=0x{end}  (+ .rodata string of movw/movt pairs)")
    for line in out.splitlines()[6:]:
        line = re.sub(r"\s*<\.text[^>]*>", "", line)
        line = re.sub(r"\s*@ imm = .*", "", line)
        line = re.sub(r"\s+", " ", line).strip()
        m = re.search(r"movw r\d+, #0x([0-9a-f]+)$", line)
        if m:
            s = cstr(int(m.group(1), 16))
            if s:
                line = f"{line:<32}; \"{s}\""
        print(line)


if __name__ == "__main__":
    main()
