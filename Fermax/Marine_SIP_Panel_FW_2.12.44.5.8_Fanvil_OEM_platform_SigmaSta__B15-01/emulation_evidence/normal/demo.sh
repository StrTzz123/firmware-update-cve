#!/bin/sh
echo '[B15] virtio NIC as br0, no hardware bridge'
ifconfig lo 127.0.0.1
ip link set eth0 name br0
ifconfig br0 192.168.1.179 netmask 255.255.255.0 up || ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up

if [ -f /customer/share/etc/default_sys_config.txt ];then
	ln -sf /customer/share/etc/default_sys_config.txt /userdata/cfg/default_sys_config.txt
	echo "default_sys_config.txt soft link success!"
fi

if [ -f /customer/share/etc/vNcDotNameMap.txt ];then
	ln -sf /customer/share/etc/vNcDotNameMap.txt /userdata/cfg/vNcDotNameMap.txt
	echo "vNcDotNameMap.txt soft link success!"
fi

if [ -f /customer/share/etc/cert/openvpn.tar.gz ];then
	if [ -d /userdata/etc/user/cert/openvpn ];then
	  echo "file /userdata/etc/user/cert/openvpn is exist!"
	else
	  tar -zxvf /customer/share/etc/cert/openvpn.tar.gz -C /userdata/etc/user/
	fi
fi

if [ -f /customer/bin/vdsp/vdsp_prop_default ];then
	cp -rf /customer/bin/vdsp/vdsp_prop_* /userdata/vdsp/
	echo "vdsp_prop_default cp success!"
fi

if [ -f /customer/share/etc.tar.gz ];then
	  tar -zxvf /customer/share/etc.tar.gz -C /userdata
fi

if [ -f /customer/bin/audio_config.txt ];then
	cp -rf /customer/bin/audio_config*.txt /userdata/vdsp/
	echo "audio_config.txt cp success!"
fi

if [ -d /customer/bin/audioProfile ];then
  rm -rf /userdata/etc/default/audioProfile
	cp -rf /customer/bin/audioProfile /userdata/etc/default/
	echo "audio profile cp success!"
fi

echo 0 > /var/run/postdetect 
if [ -x /sbin/getFirstEvent ]; then 
	retValue=`getFirstEvent` 
	echo $retValue 
	pond=${retValue#*@}
	echo $pond 
	if [ "$pond" == "108" ] || [ "$pond" == "103" ] || [ "$pond" == "105" ] || [ "$pond" == "106" ] || [ "$pond" == "2" ]; then 
		echo 1 > /var/run/postdetect 
	fi 
fi 

keyValue=`cat /var/run/postdetect` 
if [ "$keyValue" == "1" ]; then
	httpd -h /webroot -p 8080 & 
	post & 
else 
	cd /customer/bin/
	LD_PRELOAD=/lab/audio.so ./I10V &
	if [ -f egs_device_acc ]; then 
	mkdir -p /userdata/etc/user/syslog
	./egs_device_acc &
	./egs_daemon.sh & 
	else 
	daemon.sh & 
	fi 
fi 
if [ -f /usr/sbin/ipwatchd ]; then 
/usr/sbin/ipwatchd -c /etc/ipwatchd.conf 
fi 
