echo "--- device that already finished setup: initialized=1 is committed BEFORE routerd starts"
uci set system.@system[0].initialized=1
uci commit system
echo "initialized=$(uci -q get system.@system[0].initialized)"
echo "--- unauthenticated ACL before routerd start:"; md5sum /usr/share/rpcd/acl.d/unauthenticated.json
