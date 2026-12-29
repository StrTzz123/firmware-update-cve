#!/usr/bin/env bash
virt() {
    local mode="$1" dest="$2"
    export KDIR="$HOME/datasets/kernels/arm_virt"
    mkdir -p "$dest"
    python "$BASE/out/mkimage.py" "$mode" >>"$O/build.log" 2>&1
    echo "$mode start=$(date -Is)" >> "$O/run.status"
    timeout --kill-after=10s 260s "${iso[@]}" --bind "$dest" "$dest" --bind "$W/tmp" /tmp --setenv HOME "$W" -- \
        "$HOME/.conda/envs/iotverify/bin/python" "$BASE/out/runvm.py" "$dest" "$mode"
    echo "$mode end=$(date -Is)" >> "$O/run.status"
    pgrep -a qemu-system | grep -F B08-08-virt && return 1
    return 0
}
