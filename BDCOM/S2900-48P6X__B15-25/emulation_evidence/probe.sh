#!/bin/bash
cd "$HOME/IotAgentQemu" || exit 2
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$WORK/unpacked" --probe "GET /" --json "$OUT/boot.json" >"$OUT/boot.log" 2>&1
rc=$?
echo "$rc" >"$OUT/boot.exit"
if [ ! -s "$OUT/boot.json" ] && python -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then
    cp "$OUT/boot.log" "$OUT/boot.json"
    echo "boot.json copied verbatim from boot.log (early return, exit $rc)" >"$OUT/boot.source"
fi
exit "$rc"
