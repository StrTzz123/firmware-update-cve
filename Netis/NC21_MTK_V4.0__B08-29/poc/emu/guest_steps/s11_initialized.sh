echo "--- simulate the end of the setup wizard: uci set system.@system[0].initialized=1 ; uci commit system"
uci set system.@system[0].initialized=1
uci commit system
sleep 3
echo "initialized=$(uci -q get system.@system[0].initialized)"
echo "--- rpcd ACL files:"; md5sum /usr/share/rpcd/acl.d/*; ls -l /usr/share/rpcd/acl.d/
echo "passwd_set allowed in active unauthenticated ACL: $(grep -c passwd_set /usr/share/rpcd/acl.d/unauthenticated.json)"
echo "--- ubus_rpc_sessionacl_file_owner: $(ls -l /usr/share/rpcd/acl.d/unauthenticated.json)"
