#!/usr/bin/env bash
# Level-2 emulation: run the device's own firmware checker (libsal.so.0.0, unmodified) under
# qemu-mips inside a bubblewrap jail.  Everything is read-only; no network, no host /etc, /tmp.
#
#   run_l2.sh <rootfs> <harness.cgi> <image dir> [image ...]
#
# <rootfs> is the unpacked initramfs with the expanded /sqfs tree (unpack.py). The vendor
# /lib only contains symlinks with absolute targets (/sqfs/lib/...), which qemu's -L prefix
# cannot resolve, so the shared objects are materialised by soname in a scratch directory
# and bind-mounted as /lib of the jail. The harness copy must be executable (chmod 755).
set -euo pipefail
RF=$(realpath "$1"); HARNESS=$(realpath "$2"); IMGS=$(realpath "$3"); shift 3 || true
HD=$(dirname "$HARNESS"); HB=$(basename "$HARNESS")
J="$IMGS/jail"; mkdir -p "$J/lib"
# resolve a (chain of) symlink(s) inside the rootfs: absolute targets such as /sqfs/lib/x
# are relative to the *firmware* root, not to the host root
res() {
  local p="$1" t n=0
  while [ -L "$p" ]; do
    t=$(readlink "$p"); n=$((n + 1)); [ "$n" -lt 12 ] || return 1
    case "$t" in /*) p="$RF$t" ;; *) p="$(dirname "$p")/$t" ;; esac
  done
  [ -f "$p" ] && echo "$p"
}
for f in "$RF"/lib/*; do
  name=$(basename "$f")
  if src=$(res "$f"); then cp -f "$src" "$J/lib/$name"; fi
done
[ -x "$HARNESS" ] || { echo "harness not executable: $HARNESS" >&2; exit 2; }
# Optional: L2_LIBSAL=<patched libsal> substitutes a scratch copy with a stand-in for the
# flash-backed board table (make_boardconf_shim.py); the verifier functions are not touched.
SHIM="as shipped"
if [ -n "${L2_LIBSAL:-}" ]; then
  cp -f "$(realpath "$L2_LIBSAL")" "$J/lib/libsal.so.0"; cp -f "$(realpath "$L2_LIBSAL")" "$J/lib/libsal.so.0.0"
  SHIM="scratch copy with stand-in sal_sys_boardConf_get (see make_boardconf_shim.py)"
fi
echo "# libsal.so.0: $SHIM"
if [ $# -eq 0 ]; then set -- "$IMGS"/0*.bix; fi
args=()
for i in "$@"; do args+=("/l2/$(basename "$i")"); done
echo "# $(date -Is) $(qemu-mips --version | head -1)"
echo "# bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --ro-bind <scratch>/lib /lib \\"
echo "#        --ro-bind <rootfs>/sqfs /sqfs --ro-bind <rootfs>/etc /etc --ro-bind <harness dir> /h --ro-bind <img dir> /l2 \\"
echo "#        -- qemu-mips /h/$HB ${args[*]}"
rc=0
timeout 300 bwrap --unshare-all --die-with-parent \
  --ro-bind /usr /usr --symlink usr/lib64 /lib64 \
  --ro-bind "$J/lib" /lib --ro-bind "$RF/sqfs" /sqfs --ro-bind "$RF/etc" /etc \
  --ro-bind "$HD" /h --ro-bind "$IMGS" /l2 --tmpfs /tmp --dev /dev -- \
  /usr/bin/qemu-mips "/h/$HB" "${args[@]}" || rc=$?
echo "# exit status: $rc"
exit "$rc"
