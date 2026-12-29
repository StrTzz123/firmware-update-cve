#!/bin/bash
set -eu
cd "$HOME/lab_runs/B08-10" || exit 1
[[ "$BASE" == "$PWD" && "$W" == "$PWD/_work" && ! -L "$W" && -d "$W" ]] || exit 1
# Only keep PID + executable for unrelated projects on this shared host.
processes=$(pgrep -a qemu-system || :)
printf '%s\n' "$processes" | awk 'NF {print $1,$2}' > "$OUT/qemu.after.txt"
if printf '%s\n' "$processes" | grep -F "$BASE/"; then
    echo 'Workspace VM still running; retaining work files.'
    exit 1
fi
echo 'pgrep -a qemu-system | filter workspace: no match'
date -Is
sha256sum sample.fw > "$OUT/sample.after.sha256"
sha256sum -c "$OUT/sample.before.sha256"
cmp "$OUT/sample.before.sha256" "$OUT/sample.after.sha256"
rm -rf -- "$W"
test ! -e "$W"
echo '_work removed'
