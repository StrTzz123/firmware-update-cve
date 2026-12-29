#!/bin/bash
# B03-20 PoC, Level 2 (qemu-arm user mode), step 1: build the jail in which the UNMODIFIED vendor
# /bin/firmware_detect, /bin/ysunzip and the package-supplied firmware_update are executed.
#   usage: jail_build.sh <work_dir>
# <work_dir>/rootfs  = extraction of the vendor ext2 ramdisk (debugfs rdump)
# <work_dir>/images  = official.bin, poc.bin, poc_wrongpw.bin, poc_stalemd5.bin (make_poc.sh)
# Needs Go, clang/lld and /usr/bin/qemu-arm.  Next: jail_run.sh <work_dir> <image>
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
W="$1"; L="$W/l2"; J="$L/jail"; S="$(cd "$(dirname "$0")" && pwd)"
rm -rf "$L"; mkdir -p "$L/out" "$J" "$J/emu/real" "$J/emu/busybox" "$J/emu/images" "$J/emu/out" "$J/emu/real/ramdisk1"

/bin/cp -a "$W/rootfs/." "$J/"
# the real busybox ELF is bin/busybox-arm (bin/busybox is a second copy of it); keep one ELF
rm -f "$J/bin/busybox" && /bin/ln -s busybox-arm "$J/bin/busybox"
for n in official poc poc_wrongpw poc_stalemd5; do /bin/cp -f "$W/images/$n.bin" "$J/emu/images/$n.bin"; done

# --- the only non-vendor files inside the jail: emulator, trampoline, eeprom stand-in, lab scripts ---
/bin/cp -f /usr/bin/qemu-arm "$J/emu/qemu-arm"
( cd "$S" && CGO_ENABLED=0 GOCACHE="$W/.gocache" GOPATH="$W/.gopath" GOTOOLCHAIN=local go build -trimpath \
    -ldflags "-s -w" -o "$J/emu/xh" xh.go )
chmod 755 "$J/emu/xh"
clang --target=armv5te-linux-gnueabi -march=armv5te -mfloat-abi=soft -fPIC -fno-stack-protector -nostdlib \
    -fuse-ld=lld -Wl,--build-id=none -DEEPROM_IMAGE='"YSP41H0000M0199S0000N00000000000"' \
    -shared -o "$J/emu/i2cshim.so" "$S/i2cshim.c"
/bin/cp -f "$S/case.sh" "$J/emu/case.sh"; chmod 755 "$J/emu/case.sh"

cat >| "$J/emu/front.sh" <<"FR"
#!/bin/sh
# lab hook for the jail only: after the vendor busybox tar extracted the update package, every extracted
# ELF executable is fronted by the trampoline symlink, exactly like the vendor rootfs itself (the host
# kernel cannot exec ARM files; the trampoline re-enters qemu-arm on the untouched file).
tgt=""
while [ $# -gt 0 ]; do
    [ "$1" = "-C" ] && { tgt="$2"; }
    shift
done
for f in "$tgt"/*/*; do            # package layout: <tar>/firmware/<file>
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    if dd if="$f" bs=1 count=4 2>/dev/null | /bin/grep -q 'ELF'; then
        mkdir -p "/emu/real$(dirname "$f")" && /bin/mv "$f" "/emu/real$f" && /bin/ln -s /emu/xh "$f" &&
            echo "[jail] fronted extracted package binary $f" >&2
    fi
done
exit 0
FR
chmod 755 "$J/emu/front.sh"

python3 -I - "$J" <<'PY'
import os, sys
J = sys.argv[1]
busybox = os.path.join(J, "bin", "busybox-arm")
DIRS = ("bin", "sbin", "usr/bin", "usr/sbin")
REAL = os.path.join(J, "emu", "real") + "/"


def is_elf(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return False
    with open(path, "rb") as f:
        return f.read(4) == b"\x7fELF"


# resolve every link BEFORE anything is moved (link targets are recorded, not re-resolved later)
links = {}
for d in DIRS:
    for name in sorted(os.listdir(os.path.join(J, d))):
        p = os.path.join(J, d, name)
        if os.path.islink(p):
            links[p] = os.path.realpath(p)
n_elf = n_app = 0
for p, t in links.items():
    d, name = os.path.split(os.path.relpath(p, J))
    if t == busybox:
        m = os.path.join(J, "emu", "busybox", d)
        os.makedirs(m, exist_ok=True); open(os.path.join(m, name), "w").close()
        os.unlink(p); os.symlink("/emu/xh", p); n_app += 1
    elif t.startswith(J + "/") and is_elf(t):
        real = REAL + os.path.relpath(t, J)
        os.makedirs(os.path.dirname(real), exist_ok=True)
        if not os.path.exists(real):
            os.link(t, real)
        os.unlink(p); os.symlink("/emu/xh", p); n_elf += 1
for d in DIRS:
    for name in sorted(os.listdir(os.path.join(J, d))):
        p = os.path.join(J, d, name)
        if is_elf(p) and p != busybox and name != "tar":
            real = REAL + d + "/" + name
            os.makedirs(os.path.dirname(real), exist_ok=True)
            if os.path.exists(real):   # already hard-linked through a symlink that pointed at it
                os.unlink(p)
            else:
                os.rename(p, real)
            os.symlink("/emu/xh", p); n_elf += 1
print(f"##   fronted: {n_elf} vendor ELF executables, {n_app} busybox applet symlinks (bin/busybox-arm itself untouched)")
PY
# tar wrapper (installed after fronting, so nothing is written through a symlink): real vendor
# busybox tar first, then the fronting hook
rm -f "$J/bin/tar"        # (it is a trampoline symlink by now)
cat > "$J/bin/tar" <<"TW"
#!/bin/sh
/emu/qemu-arm -L / /bin/busybox-arm tar "$@"
rc=$?
/emu/front.sh "$@"
exit $rc
TW
chmod 755 "$J/bin/tar"
echo "## jail: $(find "$J" -type f -o -type l | wc -l) files; xh $(stat -c %s "$J/emu/xh") bytes ($(file -b "$J/emu/xh" | cut -c1-40)); i2cshim.so: $(file -b "$J/emu/i2cshim.so" | cut -c1-90)"
echo "## built"
