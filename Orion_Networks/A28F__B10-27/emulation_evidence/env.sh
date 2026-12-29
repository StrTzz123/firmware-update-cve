#!/bin/bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-27" || exit 1
export LAB="$PWD" W="$PWD/_work" OUT="$PWD/out"
if [[ ${B1027_REPLAY:-} =~ ^replay-[0-9]+-[0-9]+$ ]]; then
    export OUT="$LAB/out/$B1027_REPLAY"
fi
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/home/.cache" XDG_CONFIG_HOME="$W/home/.config" XDG_DATA_HOME="$W/home/.local/share"
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
umask 077
ulimit -c 0
