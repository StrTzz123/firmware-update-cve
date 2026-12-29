#!/usr/bin/env bash
# Run the auto-update PoC with real guest->server connectivity, but without any real network access:
# everything (fake update server + QEMU) runs inside a user/network namespace whose only interface
# is loopback, so slirp restrict=off can reach the forged server on 127.0.0.1 and nothing else.
# usage: run_in_netns.sh <work_dir> <out_dir> [full|autofw]
set -euo pipefail
W=$(realpath "$1"); O=$(realpath -m "$2"); S=$(cd "$(dirname "$0")" && pwd)
if [ -z "${POC_NETNS:-}" ]; then
  exec unshare -Urn sh -c 'ip link set lo up && cd "$1" && POC_NETNS=1 exec bash "$2/run_all.sh" "$3" "$4" "$5"' \
       _ "$PWD" "$S" "$W" "$O" "${3:-autofw}"
fi
exec bash "$S/run_all.sh" "$W" "$O" "${3:-autofw}"
