#!/bin/bash
# usage: run_poc.sh <lab dir> <vendor CH3HNAS-Funplug.2.4.11.bin> <out dir>
# Builds the PoC packages, boots the lab guest once and sends the unauthenticated requests (poc/run_poc.py).
set -euo pipefail
lab=$(readlink -f "$1"); bin=$(readlink -f "$2"); out=$(readlink -m "$3"); here=$(dirname "$(readlink -f "$0")")
export B10_LAB="$lab" B10_OUT="$out"
source "$lab/out/env.sh"
mkdir -p "$W/poc_pkgs" "$out"
bash "$here/make_other_bootfs.sh" "$W/poc_pkgs/bootfs_other.bin"
"$PY" -I "$here/../forge.py" "$bin" "$W/poc_pkgs" --other-bootfs "$W/poc_pkgs/bootfs_other.bin" | tee "$out/packages-manifest.txt"
"$PY" "$lab/out/run_poc.py" "$W/poc_pkgs"
