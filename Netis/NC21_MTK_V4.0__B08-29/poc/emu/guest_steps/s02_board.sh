mkdir -p /tmp/sysinfo
echo nc21 > /tmp/sysinfo/board_name
echo "board_name=$(cat /tmp/sysinfo/board_name)   (real device: /lib/ramips.sh ramips_board_detect; etc/board.d/02_network defines 'nc21')"
