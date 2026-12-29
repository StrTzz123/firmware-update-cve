echo "--- first boot, vendor's own scripts: /bin/board_detect ; /bin/config_generate ; /etc/uci-defaults/* (/etc/init.d/boot:44-45)"
sh /bin/board_detect 2>&1 | tail -2
sh /bin/config_generate 2>&1 | tail -2
echo nc21 > /tmp/sysinfo/board_name
echo "--- /etc/config/system:"; cat /etc/config/system 2>&1 | head -20
cd /etc/uci-defaults && for f in *; do
  ( . ./$f ) >/tmp/ud_$f.log 2>&1 &
  p=$!; i=0
  while kill -0 $p 2>/dev/null && [ $i -lt 8 ]; do sleep 1; i=$((i+1)); done
  kill -0 $p 2>/dev/null && { kill $p 2>/dev/null; echo "uci-defaults $f: still running after ${i}s, killed"; }
  wait $p 2>/dev/null; r=$?; [ $r -ne 0 ] && echo "uci-defaults $f rc=$r: $(tail -1 /tmp/ud_$f.log | cut -c1-100)"
done
echo "uci-defaults finished"
echo "--- state after first boot:  initialized / admin / passwd:"
echo "initialized=$(uci -q get system.@system[0].initialized)"
echo "admin=$(uci -q get system.@system[0].admin)"
echo "passwd=$(uci -q get system.@system[0].passwd)"
echo "--- rpcd ACL files:"; md5sum /usr/share/rpcd/acl.d/*; ls -l /usr/share/rpcd/acl.d/
echo "passwd_set allowed in active unauthenticated ACL: $(grep -c passwd_set /usr/share/rpcd/acl.d/unauthenticated.json)"
