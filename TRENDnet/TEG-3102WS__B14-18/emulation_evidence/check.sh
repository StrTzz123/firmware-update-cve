#!/bin/bash
set -euo pipefail
scripts=$(cd "$(dirname "$0")" && pwd)
export O="$O/check"
mkdir "$O"
tail -n1 "$W/rootfs/etc/rc" | grep -q '^[[:space:]]*Mercury\.snos[[:space:]]*$'
sed '/^exec \/init$/,$d' "$scripts/guest-init.sh" >"$O/guest-init.sh"
cat >>"$O/guest-init.sh" <<'GUEST'
# Trace only the return status of the foreground command at end of /etc/rc.
cat >>/etc/rc <<'POST_RC'

b14_rc=$?
echo "[B14:check] Mercury.snos exit=$b14_rc"
exit "$b14_rc"
POST_RC
exec /init
GUEST
bash "$scripts/pack.sh"
CHECK_ASSETS=yes python "$scripts/boot-malta.py"

