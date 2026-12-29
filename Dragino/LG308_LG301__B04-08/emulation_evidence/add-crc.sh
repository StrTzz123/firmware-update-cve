#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B04-08/out/env.sh"
cp "$WORK/lib/modules/4.19.0-21-4kc-malta/kernel/crypto/crc32c_generic.ko" "$WORK/modules/"
(cd "$WORK" && sha256sum modules/*.ko) > "$OUT/module-set.sha256"
