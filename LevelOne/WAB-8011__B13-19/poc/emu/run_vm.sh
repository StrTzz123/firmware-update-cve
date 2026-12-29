#!/bin/bash
# Start ONE emulated WAB-8011 (B13-19) in a private network namespace and drive it with vmc.py.
#   0. unzip the vendor package and unsquashfs it into <work>/rootfs and <work>/ubin (see README_run.md of
#      emulation_evidence/), copy this directory's guest-*.sh, mon2.sh, check.sh, write_test.sh, a busybox
#      copy named "ash", the PoC images and the vendor .ubin into <work>/extra as done by the report
#   env: R=<report_dir> W=$R/_work O=<log dir>
#   1. bash build_initrd.sh $W
#   2. mkdir -p $O && bwrap --ro-bind / / --bind "$R" "$R" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
#         python3 -u vmd.py "$W" "$O" &
#   3. python3 vmc.py "$W" '{"op":"wait_ready","timeout":150}'
#      python3 vmc.py "$W" '{"op":"serial","line":"ls -l /var/upgrade-app","timeout":20}'
#      python3 vmc.py "$W" '{"op":"sh","cmd":"python3 poc_web_upload.py --image <work>/poc/img_B.bin","timeout":240}'
#   4. python3 vmc.py "$W" '{"op":"stop"}'; pgrep -a qemu-system | grep <report_dir>
set -euo pipefail
R="$(cd "$(dirname "$0")/../.." && pwd)"; W="$R/_work"; O="${1:-$W/emu.out}"
mkdir -p "$O"
bwrap --ro-bind / / --bind "$R" "$R" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
    python3 -u "$R/poc/emu/vmd.py" "$W" "$O"
