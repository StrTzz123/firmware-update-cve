#!/bin/bash
# B09-02 PoC, Level 2 (qemu-arm user mode), step 1: build the jail in which the UNMODIFIED vendor
# /bin/brmd5 and /bin/brmd5_dbg are executed with the vendor shell / coreutils they spawn.
#   usage: bash l2_jail_build.sh <work_dir> <rootfs_dir> <image_dir>
# <work_dir>/l2/jail = copy of the vendor ext2 ramdisk (debugfs rdump) with every executable ELF
# fronted by the trampoline; <image_dir>/*.img are the images under test (official + forged).
# Needs Go (~/go/bin) and /usr/bin/qemu-arm.   Next: bash l2_run.sh <work_dir> <case> [...]
set -euo pipefail
export PATH=$HOME/.local/go/bin:$PATH
W="$1"; ROOTFS="$2"; IMGDIR="$3"; L="$W/l2"; J="$L/jail"; S="$(cd "$(dirname "$0")" && pwd)"
rm -rf "$L"; mkdir -p "$L/out" "$J/emu/real" "$J/emu/busybox" "$J/emu/img"
/bin/cp -a "$ROOTFS/." "$J/"
find "$J" -type d ! -perm -u=rx -exec chmod u+rx '{}' \; 2>/dev/null || true
for f in "$IMGDIR"/*.img; do /bin/cp -f "$f" "$J/emu/img/"; done

# --- the only non-vendor files inside the jail: emulator, trampoline, test images, lab script ---
/bin/cp -f /usr/bin/qemu-arm "$J/emu/qemu-arm"
( cd "$S" && CGO_ENABLED=0 GOCACHE="$W/.gocache" GOPATH="$W/.gopath" GOTOOLCHAIN=local GOFLAGS=-mod=mod \
  go build -trimpath -ldflags "-s -w" -o "$J/emu/xh" xh.go )
chmod 755 "$J/emu/xh" "$J/emu/qemu-arm"
/bin/cp -f "$S/l2_case.sh" "$J/emu/case.sh"; chmod 755 "$J/emu/case.sh"

python3 -I - "$J" <<'PY'
import os, sys
J = sys.argv[1]
busybox = os.path.join(J, "bin", "busybox")
DIRS = ("bin", "usr/bin", "usr/sbin")          # /sbin -> bin
REAL = os.path.join(J, "emu", "real")


def is_elf(path):
    if os.path.islink(path) or not os.path.isfile(path):
        return False
    with open(path, "rb") as f:
        return f.read(4) == b"\x7fELF"


bb_ino = os.stat(busybox).st_ino


def in_jail(p):
    """Resolve a symlink target inside the jail (absolute link targets such as /bin/busybox
    would otherwise be resolved against the server root)."""
    t = os.readlink(p)
    if t.startswith("/"):
        return os.path.realpath(J + t)
    return os.path.realpath(p)


# record every symlink's target BEFORE anything is moved or replaced
links = {}
for d in DIRS:
    for name in sorted(os.listdir(os.path.join(J, d))):
        p = os.path.join(J, d, name)
        if os.path.islink(p):
            links[p] = in_jail(p)
# directory links of the vendor rootfs (e.g. /sbin -> bin) are repeated below /emu/real
for d in DIRS + ("",):
    base = os.path.join(J, d) if d else J
    for name in sorted(os.listdir(base)):
        p = os.path.join(base, name)
        if os.path.islink(p) and os.path.isdir(p):
            t = os.path.join(REAL, os.path.relpath(p, J))
            os.makedirs(os.path.dirname(t), exist_ok=True)
            if not os.path.lexists(t):
                os.symlink(os.readlink(p), t)
n_elf = n_link = n_app = 0
for p, t in links.items():
    if t == busybox:                                        # busybox applet link
        marker = os.path.join(J, "emu", "busybox", os.path.basename(p))
        open(marker, "w").close()
        os.unlink(p); os.symlink("/emu/xh", p); n_app += 1
    elif t.startswith(J + "/") and is_elf(t):               # link to a vendor ELF (e.g. sh -> bash)
        real = os.path.join(REAL, os.path.relpath(p, J))
        os.makedirs(os.path.dirname(real), exist_ok=True)
        if not os.path.exists(real):
            os.link(t, real)
        os.unlink(p); os.symlink("/emu/xh", p); n_link += 1
for d in DIRS:
    for name in sorted(os.listdir(os.path.join(J, d))):
        p = os.path.join(J, d, name)
        if is_elf(p) and os.stat(p).st_ino != bb_ino:
            real = os.path.join(REAL, d, name)
            os.makedirs(os.path.dirname(real), exist_ok=True)
            if os.path.exists(real):        # already hard-linked through a symlink that points at it
                os.unlink(p)
            else:
                os.rename(p, real)
            os.symlink("/emu/xh", p); n_elf += 1
assert os.stat(busybox).st_ino == bb_ino and not os.path.islink(busybox), "busybox was fronted"
print(f"##   fronted: {n_elf} vendor ELF files, {n_link} links to vendor ELFs, {n_app} busybox applet links"
      f" (bin/busybox itself untouched)")
PY
echo "## jail: $(find "$J" -type f -o -type l | wc -l) files; xh $(stat -c %s "$J/emu/xh") bytes ($(file -b "$J/emu/xh" | cut -c1-60))"
echo "## built"
