#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
# This experiment links to symbols of the installed QEMU build (private ABI).
sha256sum --check "$LAB/out/tools.sha256"
cp "$LAB/out/board.c" "$W/board.c"
if [[ -n "${1:-}" && "$1" != 7 ]]; then
    patch -s "$W/board.c" < "$LAB/out/versions/v$1.patch"
fi
gcc -O2 -Wall -fPIC -shared "$W/board.c" -o "$W/board.next.so"
mv "$W/board.next.so" "$W/board.so"
