echo "--- sh -x /sbin/sysupgrade -T /tmp/crafted_fwtool.bin   (only the check-related lines are shown)"
sh -x /sbin/sysupgrade -T /tmp/crafted_fwtool.bin 2>&1 | grep -E 'sysupgrade_image_check=|fwtool -q|json_load|^\+ device=|json_select|\[ nc21 = |json_get_var dev|platform_check_image|get_magic_long|^\+ magic=|\[ 27051956|return 0$|exit 0$' | cut -c1-120 | head -40
echo "--- metadata the vendor fwtool extracts from the crafted image:"
fwtool -q -i /tmp/meta.crafted /tmp/crafted_fwtool.bin; cat /tmp/meta.crafted; echo "fwtool -i rc=$?"
