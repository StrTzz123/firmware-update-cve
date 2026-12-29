sleep 4
echo "--- unauthenticated ACL after routerd start:"; md5sum /usr/share/rpcd/acl.d/*; ls -l /usr/share/rpcd/acl.d/
echo "passwd_set allowed in active unauthenticated ACL: $(grep -c passwd_set /usr/share/rpcd/acl.d/unauthenticated.json)"
echo "--- routerd log:"; tail -6 /tmp/routerd.log
echo "--- admin / passwd:"; echo "admin=$(uci -q get system.@system[0].admin) passwd=$(uci -q get system.@system[0].passwd)"
