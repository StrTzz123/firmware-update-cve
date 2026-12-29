#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-08/_work"
export HOME="$PWD" PATH=/usr/bin:/bin TMPDIR="$PWD" XDG_CACHE_HOME="$PWD/.cache" PYTHONDONTWRITEBYTECODE=1
export PKG_CONFIG_PATH="$PWD/deps/usr/lib/x86_64-linux-gnu/pkgconfig"
m=qemu-10.2.1/target/mips
a="$m/cpu-defs.c.inc"
b="$m/tcg/system/special_helper.c"
cp "$a" "$a.isa"
cp "$b" "$b.orig"
python3 - "$a" "$b" <<'PY'
from pathlib import Path
import sys
cpu,eret=map(Path,sys.argv[1:])
s=cpu.read_text()
start=s.index('.name = "MIPS64R2-generic"')
f=s.index('.CP0_Config3 = MIPS_CONFIG3 | ',start)
assert f<s.index('.mmu_type',start)
cpu.write_text(s[:f]+s[f:].replace('.CP0_Config3 = MIPS_CONFIG3 | ','.CP0_Config3 = MIPS_CONFIG3 | (1 << CP0C3_ULRI) | ',1))
s=eret.read_text()
old='    compute_hflags(env);\n    debug_post_eret(env);'
assert old in s
eret.write_text(s.replace(old,'''    compute_hflags(env);
    /* The legacy Octeon N32 userspace expects its thread pointer in k0.
     * Mirror Linux's per-thread UserLocal on a return to user mode only. */
    if ((env->hflags & MIPS_HFLAG_KSU) == MIPS_HFLAG_UM &&
        (env->insn_flags & INSN_OCTEON)) {
        env->active_tc.gpr[26] = env->active_tc.CP0_UserLocal;
    }
    debug_post_eret(env);''',1))
PY
diff -u "$a.orig" "$a" || :
diff -u "$b.orig" "$b" || :
cd qbuild
nice -n 10 ninja -j8 qemu-system-mips64
