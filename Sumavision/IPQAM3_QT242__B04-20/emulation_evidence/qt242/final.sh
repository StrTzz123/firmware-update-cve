#!/usr/bin/env bash
set -eu
E=out/qt242
LAB_FPGA=1 LAB_EMAC=1 FOLLOW_HOME=1 DELAYS="0.3 2 10 25 25 23 20 22 24 29" SCRIPT="$E/final.uart" bash "$E/status.sh" final
