#!/usr/bin/env python3
"""xref_priv.py <check-for-update>  -- list every call site of the privilege-changing and exec functions.

Supports a statement of CVE report B07-14: the updater changes credentials only inside
SpawnProcess::Execute (0x434050), at 0x4344fc-0x4345b4, behind the object's drop-privileges member
(+0x58) -- a branch that Apply() (0x429560) never takes, because the constructor at 0x429078 clears
that member and nothing sets it again.
"""
import os
import re
import sys

sys.dont_write_bytecode = True               # keep poc/ free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM  # noqa: E402
from elftools.elf.elffile import ELFFile  # noqa: E402

from disasm import Image  # noqa: E402

PAT = re.compile(r"^(setgroups|setgid|setuid|setregid|setreuid|setresgid|setresuid|cap_init|cap_set_flag"
                 r"|cap_set_proc|cap_free|prctl|execvp|execv|fexecve|posix_spawn|system|popen|fork|vfork)$")


def main(argv):
    img = Image(argv[1])
    text = ELFFile(open(argv[1], "rb")).get_section_by_name(".text")
    names = {a: n for a, n in img.plt.items() if PAT.match(n)}
    print("PLT stubs of interest: %s" % ", ".join("%s@0x%x" % (n, a) for a, n in sorted(names.items())))
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.skipdata = True
    code = img.blob[text["sh_offset"]:text["sh_offset"] + text["sh_size"]]
    for ins in md.disasm(code, text["sh_addr"]):
        m = re.search(r"#(0x[0-9a-f]+)", ins.op_str) if ins.mnemonic == "bl" else None
        if m and int(m.group(1), 16) in names:
            print("  0x%x: bl %s" % (ins.address, names[int(m.group(1), 16)]))


if __name__ == "__main__":
    main(sys.argv)
