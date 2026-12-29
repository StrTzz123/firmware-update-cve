#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-08/_work"
export PATH=/usr/bin:/bin
export TMPDIR=$PWD XDG_CACHE_HOME="$PWD/.cache" PIP_CACHE_DIR="$PWD/.cache/pip" PIP_DISABLE_PIP_VERSION_CHECK=1 HOME="$PWD"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export PKG_CONFIG_PATH="$PWD/deps/usr/lib/x86_64-linux-gnu/pkgconfig"
lib="$PWD/deps/usr/lib/x86_64-linux-gnu"
sed -i "s|^prefix=.*|prefix=$PWD/deps/usr|" "$PKG_CONFIG_PATH/slirp.pc"
ln -sfn /usr/lib/x86_64-linux-gnu/libslirp.so.0 "$lib/libslirp.so.0"
ln -sfn /usr/lib/x86_64-linux-gnu/libfdt.so.1 "$lib/libfdt.so.1"
q=$PWD/qemu-10.2.1
defs=$q/target/mips/cpu-defs.c.inc
if [ ! -e "$defs.orig" ]; then cp "$defs" "$defs.orig"; fi
sed '/\.name = "MIPS64R2-generic"/,/\.mmu_type =/s/\.insn_flags = CPU_MIPS64R2,/\.insn_flags = CPU_MIPS64R2 | INSN_OCTEON,/' "$defs.orig" > "$defs"
diff -u "$defs.orig" "$defs" || :
mkdir -p qbuild
cd qbuild
"$q/configure" --target-list=mips64-softmmu --disable-download --without-default-features --enable-tcg --enable-slirp --enable-fdt=system --enable-pixman --disable-werror --disable-debug-info --extra-cflags="-I$HOME/deps/usr/include -pipe" --extra-ldflags="-L$lib" --prefix="$HOME/qemu-install" -Doptimization=1
nice -n 10 ninja -j12 qemu-system-mips64
./qemu-system-mips64 --version
