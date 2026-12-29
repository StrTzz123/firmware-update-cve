#!/bin/bash
set -euo pipefail
export kernel="$HOME/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta"
export HOME="$w/home"
cd "$base"
python out/build.py "$1"
python out/vm.py "$1"
