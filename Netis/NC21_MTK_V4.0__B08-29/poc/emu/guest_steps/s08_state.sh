echo "--- state after the unauthenticated passwd_set call:"
echo "initialized=$(uci -q get system.@system[0].initialized)"
echo "admin=$(uci -q get system.@system[0].admin)"
echo "passwd=$(uci -q get system.@system[0].passwd)"
echo "--- rpcd ACL files:"; md5sum /usr/share/rpcd/acl.d/*; ls -l /usr/share/rpcd/acl.d/
echo "passwd_set allowed in active unauthenticated ACL: $(grep -c passwd_set /usr/share/rpcd/acl.d/unauthenticated.json)"
echo "--- routerd log:"; tail -6 /tmp/routerd.log
echo "--- /etc/passwd, /etc/shadow (admin):"; grep "^admin" /etc/passwd /etc/shadow
