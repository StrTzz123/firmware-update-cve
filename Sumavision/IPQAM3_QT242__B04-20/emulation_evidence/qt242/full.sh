#!/usr/bin/env bash
set -eu
E=out/qt242
LAB_FPGA=1 LAB_EMAC=1 DELAYS="${DELAYS:-0.3 2 10 25 25 23 20 22}" SCRIPT="$E/full.uart" bash "$E/status.sh" "$1"
