#!/bin/bash
# Run ONE PoC VM inside a loopback-only network namespace together with a lab HTTP server
# that serves the test images to the guest (10.0.2.2 = host side of the QEMU user network).
# The namespace has no external connectivity, so the guest cannot reach anything else.
set -u
W=$1; TAG=$2; LIMIT=$3
exec unshare -Urn -- bash -c '
  ip link set lo up 2>/dev/null
  cd "$1/img" || exit 1
  python3 -I -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &
  HTTP=$!
  trap "kill $HTTP 2>/dev/null" EXIT
  exec python3 -I "$1/emu/run_vm.py" "$1" "$2" "$3"
' _ "$W" "$TAG" "$LIMIT"
