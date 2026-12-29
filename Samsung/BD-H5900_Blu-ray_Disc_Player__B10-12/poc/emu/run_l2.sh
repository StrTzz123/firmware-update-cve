#!/bin/bash
# Level-2 (qemu-user) verification of the B10-12 .RUF integrity check in bdpprog (Samsung B-HM60BSPWWB-1016.3).
#
# usage: run_l2.sh <unpacked_rootfs> <original bdpprog> <image dir> <work dir>
#   image dir must hold  original.RUF / tampered_no_md5.RUF / tampered_remd5.RUF  (see ../tamper_ruf.py)
#
# The unmodified vendor check function sub_82CE34 is called through an entry-patch driver (make_harness.py)
# under a static qemu-arm with the firmware's own ld-linux.so.3 / libc / libcrypto inside a chroot jail that
# has its own mount, network and PID namespaces.  The image under test is bind-mounted read-only at
# /data/image.ruf; the return value of sub_82CE34 becomes the exit status (& 0xff):
#   1 = MD5 matches, 0 = mismatch, 254 = CHECKSUM_HEADER/TAIL not found (-2), 255 = open/read error (-1)
set -u
ulimit -c 0                      # no host core dumps if the guest aborts
ROOTFS=$1; ORIG=$2; IMGDIR=$3; WORK=$4
HERE=$(cd "$(dirname "$0")" && pwd)
J="$WORK/jail"
rm -rf "${J:?}"; mkdir -p "$J"/{dev,proc,tmp,lab,data,mnt/rootfs_enc_it/usr/local/lib}
"$HOME/.conda/envs/iotverify/bin/python" -I "$HERE/make_harness.py" "$ORIG" "$J/lab/bdpprog.md5" || exit 3
chmod 755 "$J/lab/bdpprog.md5"
cp /usr/bin/qemu-arm "$J/tmp/qemu-arm"; chmod 755 "$J/tmp/qemu-arm"
# libskmem.so has a constructor (kmem_init) that aborts unless it can open /dev/kmem; a sparse regular file
# is enough for the loader to get past it (the MD5 check does not use skmem).
truncate -s 256M "$J/dev/kmem"
# libaacs.so / libbdplus.so are dangling symlinks into /mnt/rootfs_enc_it (not shipped in the .RUF);
# the dynamic loader only needs them to exist. A copy of another vendor library serves as an empty stand-in.
cp "$ROOTFS/usr/local/lib/libhdcp2x.so" "$J/mnt/rootfs_enc_it/usr/local/lib/libaacs.so"
cp "$ROOTFS/usr/local/lib/libhdcp2x.so" "$J/mnt/rootfs_enc_it/usr/local/lib/libbdplus.so"

head -c 1048576 "$IMGDIR/original.RUF" > "$WORK/no_marker.RUF"     # negative control: no CHECKSUM markers
for name in original tampered_no_md5 tampered_remd5 no_marker missing; do
  case "$name" in
    missing)   img="(not present)";;
    no_marker) img="$WORK/no_marker.RUF";;
    *)         img="$IMGDIR/$name.RUF";;
  esac
  echo "### scenario: $name"
  if [ "$name" != missing ]; then python3 -I "$HERE/image_info.py" "$img"; fi
  echo "# unshare -Urmnpf --kill-child=SIGKILL python3 jail_run.py <jail> --ro-bind <rootfs>/{lib,usr/lib,usr/local/lib} \\"
  echo "#     --bindfile /dev/{null,zero,urandom} --bindfile <image>:/data/image.ruf -- /tmp/qemu-arm -L / \\"
  echo "#     -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib /lab/bdpprog.md5        # image: $img"
  rc=99
  if [ "$name" = missing ]; then
    rm -f "$J/data/image.ruf"                                     # nothing is bound: the path does not exist in the jail
    timeout -k 5 600 unshare -Urmnpf --kill-child=SIGKILL /usr/bin/python3 "$HERE/jail_run.py" "$J" \
        --ro-bind "$ROOTFS/lib:/lib" --ro-bind "$ROOTFS/usr/lib:/usr/lib" --ro-bind "$ROOTFS/usr/local/lib:/usr/local/lib" \
        --bindfile /dev/null:/dev/null --bindfile /dev/zero:/dev/zero --bindfile /dev/urandom:/dev/urandom -- \
        /tmp/qemu-arm -L / -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib /lab/bdpprog.md5 </dev/null
    rc=$?
  else
    timeout -k 5 600 unshare -Urmnpf --kill-child=SIGKILL /usr/bin/python3 "$HERE/jail_run.py" "$J" \
        --ro-bind "$ROOTFS/lib:/lib" --ro-bind "$ROOTFS/usr/lib:/usr/lib" --ro-bind "$ROOTFS/usr/local/lib:/usr/local/lib" \
        --bindfile /dev/null:/dev/null --bindfile /dev/zero:/dev/zero --bindfile /dev/urandom:/dev/urandom \
        --bindfile "$img:/data/image.ruf" -- \
        /tmp/qemu-arm -L / -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib /lab/bdpprog.md5 </dev/null
    rc=$?
  fi
  case "$rc" in
    0|1|254|255) echo "# sub_82CE34 return value (exit status & 0xff): $rc   [$rc = $( [ $rc = 1 ] && echo 'digest matches - ACCEPTED' || ([ $rc = 0 ] && echo 'digest mismatch - REJECTED' || ([ $rc = 254 ] && echo '-2: CHECKSUM_HEADER/TAIL not found' || echo '-1: open/read failure')))]";;
    *) echo "# HARNESS ERROR (no verdict), exit status $rc";;
  esac
done
