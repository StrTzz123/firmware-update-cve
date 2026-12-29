#!/bin/bash
# Build the lab QEMU 10.2.1 (mips64-softmmu) that can run the FVS336Gv3 Octeon N32
# userland on the Debian Malta kernel. Same three local patches as the Codex run
# (emulation_evidence/build.sh + tls-register.sh), applied before a single build:
#   1. MIPS64R2-generic: INSN_OCTEON (execute Cavium Octeon instructions)
#   2. MIPS64R2-generic: CP0C3_ULRI (kernel manages UserLocal itself)
#   3. eret: on return to user mode mirror CP0_UserLocal into $26 (legacy N32 TLS pointer)
# Everything is downloaded/built inside <report_dir>/_work/emu (nothing is installed globally).
set -euo pipefail
RD=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/NETGEAR/ProSAFE_FVS336Gv3__B13-08
export PATH=/usr/bin:/bin
W=$RD/_work/emu
cd "$W"
export TMPDIR=$W XDG_CACHE_HOME="$W/.cache" PIP_CACHE_DIR="$W/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1 HOME="$W"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
date -u
fetch_file() {
  echo "fetch $1"
  curl -q -fsSL --connect-timeout 15 --max-time 300 --retry 2 "$1" -o "$2"
  echo "$3  $2" | sha256sum -c -
}
[ -f kernel.deb ] || fetch_file https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-5kc-malta_4.19.249-2_mips.deb kernel.deb e7da070b41db1560b68fbe3252680e90e4a1056425b46409d94f5c9acddae465
mkdir -p boot lib/modules
dpkg-deb --fsys-tarfile kernel.deb | tar xf - --wildcards './boot/config-*' './boot/vmlinux-*' '*/mii.ko' '*/pcnet32.ko' '*/8021q.ko' '*/garp.ko' '*/mrp.ko' '*/stp.ko' '*/llc.ko' '*/bridge.ko' '*/dummy.ko' '*/br_netfilter.ko'
find . -name '*.ko' -exec mv {} lib/modules/ \;
fetch_file https://download.qemu.org/qemu-10.2.1.tar.xz qemu-10.2.1.tar.xz a3717477d8e2c84d630bfffbc20f6cd3293eb45aa1e6dac6d0cc27689991c9e1
fetch_file https://archive.ubuntu.com/ubuntu/pool/main/libs/libslirp/libslirp-dev_4.9.1-1ubuntu1.1_amd64.deb slirp.deb 75f1f23bbb61fff3c267c0cb77d1d657f7122ca17fff63a3f412fb8aa19d97b8
fetch_file https://archive.ubuntu.com/ubuntu/pool/main/d/device-tree-compiler/libfdt-dev_1.7.2-2ubuntu1_amd64.deb fdt.deb f265b68fd2aee0bdf5e383e12258ff8ac6377301034d2109bcd0825d0b8461f6
dpkg-deb -x slirp.deb deps
dpkg-deb -x fdt.deb deps
tar -xJf qemu-10.2.1.tar.xz --exclude='qemu-10.2.1/roms/*/*' --exclude='qemu-10.2.1/tests/*/data/*' --exclude='qemu-10.2.1/tests/tcg/*/*/*' --exclude='*/.git/*'
export PKG_CONFIG_PATH="$W/deps/usr/lib/x86_64-linux-gnu/pkgconfig"
lib="$W/deps/usr/lib/x86_64-linux-gnu"
sed -i "s|^prefix=.*|prefix=$W/deps/usr|" "$PKG_CONFIG_PATH/slirp.pc"
ln -sfn /usr/lib/x86_64-linux-gnu/libslirp.so.0 "$lib/libslirp.so.0"
ln -sfn /usr/lib/x86_64-linux-gnu/libfdt.so.1 "$lib/libfdt.so.1"
q=$W/qemu-10.2.1
a="$q/target/mips/cpu-defs.c.inc"
b="$q/target/mips/tcg/system/special_helper.c"
cp "$a" "$a.orig"; cp "$b" "$b.orig"
sed '/\.name = "MIPS64R2-generic"/,/\.mmu_type =/s/\.insn_flags = CPU_MIPS64R2,/\.insn_flags = CPU_MIPS64R2 | INSN_OCTEON,/' "$a.orig" > "$a"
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
mkdir -p qbuild
cd qbuild
"$q/configure" --target-list=mips64-softmmu --disable-download --without-default-features --enable-tcg --enable-slirp --enable-fdt=system --enable-pixman --disable-werror --disable-debug-info --extra-cflags="-I$W/deps/usr/include -pipe" --extra-ldflags="-L$lib" --prefix="$W/qemu-install" -Doptimization=1
nice -n 10 ninja -j8 qemu-system-mips64
./qemu-system-mips64 --version
date -u
echo BUILD_OK
