#!/bin/sh
echo "Content-type: text/html"
echo ""
echo "<HTML><HEAD><TITLE>Copyright: Conceptronic 2009</TITLE></HEAD><script type=text/javascript>if(document.cookie.indexOf('2L:CH3HNAS')<0){ location.replace ('/login.htm');}</script><BODY>"

. /usr/libexec/modules/modules.conf
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH

replaceFile=/bin/replaceFile

SMB_PASSWD_PROG=/usr/local/samba/sbin/smbpasswd
XFS_QUOTA=/usr/local/xfsprogs/xfs_quota

SystemScript=/etc/sysconfig/system-script
ConfigPath=/etc/sysconfig/config

DHCP_TMP=${SystemScript}/udhcpd.tmp
format_hdd=${SystemScript}/format.sh
SingleFormat=${SystemScript}/SingleFormat.sh
scandisk_hdd=${SystemScript}/scandisk.sh
deletedisk_hdd=${SystemScript}/deletedisk.sh
raid1_rebuild=${SystemScript}/rebuilddisk.sh

SambaConfigPath=${ConfigPath}/smb
ProftpdConfigPath=${ConfigPath}/proftpd
SMB_HOST_CONF=${SambaConfigPath}/host.inc
PROFTPD_CONF=${ProftpdConfigPath}/host.conf
IFCFG=${ConfigPath}/ifcfg-eth0
DST_CONF=${ConfigPath}/dst.conf
NTP_CONF=${ConfigPath}/ntp.conf
NTP_SERVER=${ConfigPath}/ntp_server
NTP_ACTION=${ConfigPath}/ntp.action
GMT=${ConfigPath}/gmt.conf
TZINFO=${ConfigPath}/tzinfo
IDLETIME=${ConfigPath}/idletime.conf
WEBMASTER=${ConfigPath}/webmaster.conf
VERSION=${ConfigPath}/version
udhcpd_conf=${ConfigPath}/udhcpd.conf
SERVICE=${ConfigPath}/service
SpinTime=${ConfigPath}/spindown.conf
scsi_list=${ConfigPath}/scsi.list

Security=`echo ${QUERY_STRING}|/bin/awk -F\& '{print $NF}'`
[ "$Security" == "Conceptronic2009" ] || {
 echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
 echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
 return
 }

func=`echo ${QUERY_STRING}|cut '-d&' -f1`

firmware=`echo ${QUERY_STRING} | cut '-d&' -f2`
targetpath=${firmware%/*}
tempFolder=$targetpath"/.tempByMapower"

case ${func} in
 service_ssh_start)
  RSA_FILE=/etc/sysconfig/config/ssh/ssh_rsa_host_key
  PID_FILE=/var/run/dropbear.pid
  PID=`/bin/pidof ssh`
  [ "$PID" == "" ] && /usr/sbin/dropbear -r ${RSA_FILE} -P ${PID_FILE}
  ;;
 IdleTime)
  /bin/cat ${IDLETIME}
  ;;
 ToolsAdmin)
  new_password=`echo ${QUERY_STRING}|/bin/cut '-d&' -f2`
  idletime=`echo ${QUERY_STRING}|/bin/cut '-d&' -f3`
  [ "$new_password" == "NaN" ] || {
   echo "admin:${new_password}" > ${WEBMASTER}
   echo "admin:${new_password}"|/bin/chpasswd
   (echo "${new_password}";echo "${new_password}")|${SMB_PASSWD_PROG} -s -a admin >/dev/null 2>&1
   }
  echo "$idletime" > ${IDLETIME}
  ;;
 GetFirmwareData)
  DATA=`/bin/cat $VERSION`
  for i in $DATA; do
   echo "$i"|/bin/tr "^" " "
  done
  ;;
 GetHostInfo)
  Host=`/bin/cat /etc/hostname|/bin/sed 's/\ //g'`
  echo $Host
  /bin/awk -F= /workgroup/'{print $2}' ${SMB_HOST_CONF}|/bin/sed 's/\ //g'
  ;;
 GetInterface)
  Str=`/bin/dmesg|/bin/grep "eth"|/bin/grep "link up"|awk '{print $NF}'`
  for i in $Str; do
   speed=$i
  done
  echo $speed
  /bin/awk -F= /MTU/'{print $2}' $IFCFG|/bin/sed 's/\ //g'
  ;;
 GetDeviceIP)
  all="BOOTPROTO IPADDR NETMASK GATEWAY PDNS SDNS"
  for i in $all; do
   /bin/awk -F= /${i}/'{print $2}' ${IFCFG}|/bin/sed 's/\ //g'
  done
  ;;
 ChgSystemStatus)
  service_system_modify_conf ${QUERY_STRING}
  ;;
 modify_ip)
  network_modify_conf ${QUERY_STRING}
  ;;
 get_dhcp_ip)
  /bin/udhcpc -n -R -b -i eth0 --timeout=1 --tryagain=1 -s ${DHCP_TMP} >/dev/null 2>&1
  [ -f /tmp/.dhcp.tmp ] && {
   cat /tmp/.dhcp.tmp
   rm -f /tmp/.dhcp.tmp
   } || {
   echo "no_dhcp"
   }
  ;;
 GetdhcpdStatus)
  /bin/awk -F= /dhcpd/'{print $2}' ${SERVICE}|/bin/sed 's/\ //g'

  str=`/bin/awk -F= /IPADDR/'{print $2}' ${IFCFG}`
  str=${str%.*}
  echo "$str"

  start_val=`/bin/awk /start/'{print $2}' ${udhcpd_conf}|/bin/sed 's/\ //g'`
  start_val=${start_val##*.}
  echo "$start_val"

  end_val=`/bin/awk /end/'{print $2}' ${udhcpd_conf}|/bin/sed 's/\ //g'`
  end_val=${end_val##*.}
  echo "$end_val"

  router_val=`/bin/awk /route/'{print $3}' ${udhcpd_conf}|/bin/sed 's/\ //g'`
  router_val=${router_val##*.}
  echo "$router_val"

  /bin/awk /option\ lease/'{print $3}' ${udhcpd_conf}|/bin/sed 's/\ //g'

  DNS=`/bin/cat ${udhcpd_conf}|/bin/grep "dns"|/bin/cut -c9-|/bin/sed 's/\ $//'`
  for i in $DNS; do
   echo "$i"
  done
  ;;
 Getdhcpleases)
  for i in `/bin/dumpleases -f /var/log/udhcpd.leases -a|/bin/grep -v "Mac Address"|/bin/sed 's/\ /^/g'`; do
   mac=`echo ${i}|/bin/awk -F^ '{print $1}'`
   ip=`echo ${i}|/bin/awk -F^ '{print $2}'`
   exp=`echo ${i}|/bin/sed 's/\^/\ /g'|/bin/cut -c35-|/bin/sed 's/\ /#/g'`
   str="${mac}^${ip}^${exp}"
   echo "$str"
  done
  ;;
 Modifydhcp)
  network_dhcpd_stop

  New_Status=`echo ${QUERY_STRING}|/bin/cut '-d&' -f2`
  Old_Status=`/bin/awk -F= /dhcpd/'{print $2}' ${SERVICE}`
  [ "$New_Status" == "$Old_Status" ] ||\
   $replaceFile "${SERVICE}" "dhcpd=$Old_Status" "dhcpd=$New_Status"

  start_val=`echo ${QUERY_STRING}|/bin/cut '-d&' -f3`
  end_val=`echo ${QUERY_STRING}|/bin/cut '-d&' -f4`
  router_val=`echo ${QUERY_STRING}|/bin/cut '-d&' -f5`
  str=`echo ${QUERY_STRING}|/bin/cut '-d&' -f6`

  start="${str}.${start_val}"
  end="${str}.${end_val}"
  router="${str}.${router_val}"

  leasetime=`echo ${QUERY_STRING}|/bin/cut '-d&' -f7`

  subnet=`/bin/awk -F= /option\ subnet/'{print $2}' ${udhcpd_conf}`

  dns_1=`echo ${QUERY_STRING}|/bin/cut '-d&' -f8`
  dns_2=`echo ${QUERY_STRING}|/bin/cut '-d&' -f9`
  DNS=`echo "${dns_1} ${dns_2}"|/bin/sed 's/\ $//'`

  network_modify_dhcpd_data > ${udhcpd_conf}
  network_dhcpd_start
  ;;
 datetime)
  /bin/date '+%Y %m %d %H %M'|/bin/tr -d '\n'
  ;;
 dstconf)
  /bin/awk -F= /DST_STATUS/'{print $2}' ${DST_CONF}
  ;;
 ntpconf)
  /bin/cat $NTP_CONF
  /bin/cat $NTP_SERVER|/bin/tr '\n' '^'
  ;;
 gmtconf)
  /bin/cat $GMT
  /bin/cat $TZINFO|/bin/tr '\n' '^'
  ;;
 ntp_action)
  cat /etc/sysconfig/config/ntp.action
  ;;
 AddNTPServer)
  ADD=`echo ${QUERY_STRING} | cut '-d&' -f2`
  echo "$ADD" >> $NTP_SERVER
  ;;
 ModNTPServer)
  NewNTP=`echo ${QUERY_STRING} | cut '-d&' -f2`
  OldNTP=`echo ${QUERY_STRING} | cut '-d&' -f3`
  $replaceFile "${NTP_SERVER}" "$OldNTP" "$NewNTP"
  ;;
 DelNTPServer)
  DEL=`echo ${QUERY_STRING} | cut '-d&' -f2`
  OLD=`/bin/cat $NTP_SERVER|/bin/grep -v "^${DEL}$"`
  echo "$OLD" > $NTP_SERVER
  ;;
 ChgDateStatus)
  ntp_action=`echo ${QUERY_STRING} | cut '-d&' -f2`
  echo "$ntp_action" > ${NTP_ACTION}
  ntpconf=`echo ${QUERY_STRING} | cut '-d&' -f3`
  tzinfo=`echo ${QUERY_STRING} | cut '-d&' -f4`
  now=`echo ${QUERY_STRING} | cut '-d&' -f5`
  DST_STATUS=`echo ${QUERY_STRING}|/bin/cut '-d&' -f6`
  OLD_DST_STATUS=`/bin/awk -F= /DST_STATUS/'{print $2}' ${DST_CONF}`
  $replaceFile "${DST_CONF}" "DST_STATUS=$OLD_DST_STATUS" "DST_STATUS=$DST_STATUS"
  echo "$ntpconf" > $NTP_CONF
  echo "$tzinfo" > $GMT

  [ "$ntp_action" == "manual" ] &&\
   date ${now}

  [ "$ntp_action" == "auto" ] &&\
   /etc/sysconfig/system-script/cron-ntp
  ;;
 RAIDSTATUS)
  RAID_MODE=`/usr/bin/mdadm -D /dev/md1|\
  /bin/awk -F: /Level/'{print $2}'|/bin/sed 's/\ //g'`

  DiskNum=0
  for scsi in SCSI0 SCSI1; do
   MODEL=`/bin/awk -F: /${scsi}/'{print $2}' ${scsi_list}`
   [ "$MODEL" == "" ] && continue || DiskNum=`expr $DiskNum + 1`
  done

  [ "$RAID_MODE" == "" ] && {
   [ $DiskNum -lt 2 ] && RAID_MODE=SingleDisk || RAID_MODE=DaulDisk
   [ $DiskNum -eq 0 ] && RAID_MODE=NoDisk
   } || {
   [ $DiskNum -lt 2 ] && RAID_MODE=SingleDisk
   }
  echo "$RAID_MODE"

  [ "$RAID_MODE" == "raid1" ] || break
  for DISK in sda sdb; do
   fdisk -l /dev/${DISK} >/dev/null 2>&1
   [ $? -eq 0 ] || {
    status=fail
    }
  done

  [ "$status" == "fail" ] && echo "not" || {
   /usr/bin/mdadm -D /dev/md1|/bin/grep "removed" >/dev/null 2>&1
   [ $? -eq 0 ] && {
    [ $DiskNum -lt 2 ] && echo "not" || {
     echo "rebuild"

     for disk in sda1 sdb1; do
      MD_STATUS=`/usr/bin/mdadm -D /dev/md1`
      echo "$MD_STATUS"|/bin/grep "$disk" >/dev/null 2>&1
      [ $? -eq 0 ] && {
       active=$disk
       break
       }
     done

     for DISK in sda sdb; do
      SIZE=`fdisk -l /dev/${DISK}|awk /${DISK}:/'{print $5}'`
      i="${DISK}=${SIZE}"
      export $i
     done

     case ${active} in
      sda1)
       [ $sdb -lt $sda ] && echo "small^sda^sdb" || echo "big^sda^sdb"
       ;;
      sdb1)
       [ $sda -lt $sdb ] && echo "small^sdb^sda" || echo "big^sdb^sda"
       ;;
     esac
     }
    } || echo "not"
   }

  STATUS=`/usr/bin/mdadm -D /dev/md1`
  [ "${STATUS}" == "" ] && echo "No" || echo "Yes"
  ;;
 Logical_Volumes)
  STATUS=`/usr/bin/mdadm -D /dev/md1`
  [ "${STATUS}" == "" ] && echo "not appear" || {
   MODE=`echo "${STATUS}"|/bin/awk -F: /Level/'{print $2}'|sed 's/\ //g'`
   [ "$MODE" == "linear" ] && MODE=JBOD ||\
    MODE=`echo $MODE| tr "[:lower:]" "[:upper:]"`
   echo "$MODE"

   /bin/df -h /dev/md1|/bin/grep "^/dev"|/bin/awk 'BEGIN{OFS="\n"}{print $2,$4}'
   echo "${STATUS}"|/bin/grep "rebuilding" >/dev/null 2>&1
   [ $? -eq 0 ] && {
    percent=`/bin/cat /proc/mdstat|/bin/awk /recovery/'{print $4}'|sed 's/\ //g'`
    echo "recovery=${percent}"
    } || echo "Ready"
   }
  ;;
 Physical_Disks)
  for disk in sda sdb; do
   [ "$disk" == "sda" ] && str="Drive 1" || str="Drive 2"
   MODEL=`/bin/smartctl -i -d ata /dev/${disk}|/bin/awk /Device\ Model/'{print $NF}'|/bin/sed 's/\ //g'`
   [ "$MODEL" == "" ] && {
    echo "${str}:--:--:No Disk:removed"
    } || {
    Capacity=`/bin/fdisk -l /dev/${disk}|/bin/awk -F, /${disk}:/'{print $1}'|/bin/awk -F: '{print $2}'|/bin/sed 's/^\ //'`
    Status=`/bin/smartctl -i /dev/${disk} -d ata|/bin/grep "SMART support is"|/bin/grep -v "Available"|/bin/awk -F: '{print $2}'|/bin/sed 's/\ //g'`

    case ${Status} in
     Disabled)
      ACT="${Status}"
      ;;
     Enabled)
      ACT=`/bin/smartctl -H -d ata /dev/${disk}|/bin/awk /overall-health/'{print $NF}'|/bin/sed 's/\ //g'`
      ;;
    esac

    echo "${str}:${MODEL}:${Capacity}:Ready:${ACT}"
    }
  done
  ;;
 SingleDisk_Volumes)
  DiskNum=0
  for scsi in SCSI0 SCSI1; do
   MODEL=`/bin/awk -F: /${scsi}/'{print $2}' ${scsi_list}`
   [ "$MODEL" == "" ] && continue || DiskNum=`expr $DiskNum + 1`
    REAL=$scsi
  done

  [ $DiskNum -eq 0 ] && {
   echo "Drive 1:--:--:No Disk"
   echo "Drive 2:--:--:No Disk"
   } || {
   [ $DiskNum -lt 2 ] && {
    MountPoint=`/bin/df|/bin/grep "^/dev/sda1"|/bin/awk '{print $NF}'`
    [ "$MountPoint" == "/home" ] && {
     TotalSize=`/bin/df -h|/bin/grep "^/dev/sda1"|/bin/awk '{print $2}'`
     FreeSize=`/bin/df -h|/bin/grep "^/dev/sda1"|/bin/awk '{print $4}'`
     }

    [ "$MountPoint" == "" ] && {
     TotalSize="--"
     FreeSize="--"
     }

    [ "$REAL" == "SCSI0" ] && {
     echo "Drive 1:${TotalSize}:${FreeSize}:format"
     echo "Drive 2:--:--:No Disk"
     } || {
     echo "Drive 1:--:--:No Disk"
     echo "Drive 2:${TotalSize}:${FreeSize}:format"
     }
    } || {
    DiskNum=0
    for disk in sda1 sdb1; do
     DiskNum=`expr $DiskNum + 1`
     TotalSize=`/bin/df -h|/bin/grep "^/dev/${disk}"|/bin/awk '{print $2}'`
     [ "$TotalSize" == "" ] && TotalSize="--"

     FreeSize=`/bin/df -h|/bin/grep "^/dev/${disk}"|/bin/awk '{print $4}'`
     [ "$FreeSize" == "" ] && FreeSize="--"

     echo "Drive ${DiskNum}:${TotalSize}:${FreeSize}:format"
    done
    }
   }
  ;;
 Extra_Disks)
  i=1; num=2
  for disk in sda sdb; do
   DiskStatus=`/bin/fdisk -l /dev/${disk}2`
   [ "$DiskStatus" == "" ] || {
    TotalSize=`/bin/df -h|/bin/grep "^/dev/${disk}2"|/bin/awk '{print $2}'`
    FreeSize=`/bin/df -h|/bin/grep "^/dev/${disk}2"|/bin/awk '{print $4}'`
    echo "Extra space (Disk_${num}):${TotalSize}:${FreeSize}:Ready"
    i=`expr $i + 1`
    num=`expr $num + 1`
    }
  done
  ;;
 USB_Disks)
  DiskNum=0
  for scsi in SCSI0 SCSI1; do
   MODEL=`/bin/awk -F: /${scsi}/'{print $2}' ${scsi_list}`
   [ "$MODEL" == "" ] && continue || DiskNum=`expr $DiskNum + 1`
  done
  SHARE_PATH_TREE=`/bin/df|/bin/grep "/home/"|/bin/grep -v "Disk_2$"|\
                  /bin/grep -v "Disk_3$"|/bin/awk '{print $1}'`

  for disk in $SHARE_PATH_TREE; do
   [ $DiskNum -lt 2 ] || {
    [ "$disk" == "/dev/sdb1" ] && continue
    }
   echo ${disk}
  done
  ;;
 USB_Disks_Data)
  dev=`echo ${QUERY_STRING}|/bin/cut '-d&' -f2`
  tmp_dev=${dev##*/}
  Volume=`/bin/df|/bin/awk /${tmp_dev}/'{print $NF}'`
  Volume=${Volume##*/} ; echo "$Volume"
  /bin/smartctl -i ${dev}|/bin/awk -F: /Device:/'{print $2}'|/bin/tr -s ' ' ' '|\
  /bin/sed 's/Version//g'|/bin/sed 's/^\ //g'|/bin/sed 's/\ $//g'
  /bin/df -h /dev/${tmp_dev}|/bin/grep "^/dev"|/bin/awk 'BEGIN{OFS="\n"}{print $2,$4}'
  #TYPE=`/bin/blkid -c /dev/null -s TYPE $dev|/bin/cut '-d=' -f2|/bin/sed 's/\"//g'|/bin/sed 's/\ //g'`
  #[ "$TYPE" == "vfat" ] && TYPE=FAT
  #TYPE=`echo $TYPE|/bin/tr "[:lower:]" "[:upper:]"`
  #echo "$TYPE"

  /bin/fdisk -l|/bin/grep "^$dev"|/bin/cut -c55-
  ;;
 SmartStatus)
  Status=`/bin/df|/bin/grep "/home$"`
  [ "$Status" == "" ] && echo "NoDisk" ||\
   /bin/smartctl -i /dev/sda -d ata|/bin/grep "SMART support is"|/bin/grep -v "Available"|/bin/awk -F: '{print $2}'|/bin/sed 's/\ //g'
  ;;
 SpinDownStatus)
  Status=`/bin/df|/bin/grep "/home$"`
  [ "$Status" == "" ] && echo "NoDisk" || {
   /bin/awk -F= /spindown/'{print $2}' ${SERVICE}|/bin/sed 's/\ //g'
   value=`/bin/cat ${SpinTime}`
   [ "$value" == "" ] && {
    echo "241" > ${SpinTime}
    value="241"
    }
   echo $value
   }
  ;;
 raid1_rebuild)
  $raid1_rebuild
  [ -f /tmp/.finish ] && /bin/rm -f /tmp/.finish || {
   echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
   echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
   }
  ;;
 Security)
  /bin/cat /dev/null > /tmp/.Security
  ;;
 format_hdd)
  mode=`echo ${QUERY_STRING} | cut '-d&' -f2`
  $format_hdd $mode
  [ -f /tmp/.finish ] && /bin/rm -f /tmp/.finish || {
   echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
   echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
   }
  ;;
 deletedisk_hdd)
  $deletedisk_hdd
  [ -f /tmp/.finish ] && /bin/rm -f /tmp/.finish || {
   echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
   echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
   }
  ;;
 scandisk_hdd)
  $scandisk_hdd
  [ -f /tmp/.finish ] && /bin/rm -f /tmp/.finish || {
   echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
   echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
   }
  ;;
 SingleFormat)
  Disk=`echo ${QUERY_STRING}|/bin/cut '-d&' -f2`
  $SingleFormat $Disk
  [ -f /tmp/.finish ] && /bin/rm -f /tmp/.finish || {
   echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
   echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
   }
  ;;
 SmartAction)
  mode=`echo ${QUERY_STRING} | cut '-d&' -f2`
  case ${mode} in
   Enable)
    /bin/smartctl -i /dev/sda -d ata -s on >/dev/null 2>&1
	/bin/smartctl -i /dev/sdb -d ata -s on >/dev/null 2>&1
    ;;
   Disable)
    /bin/smartctl -i /dev/sda -d ata -s off >/dev/null 2>&1
	/bin/smartctl -i /dev/sdb -d ata -s off >/dev/null 2>&1
    ;;
  esac
  ;;
 SpinDownAction)
  new_Status=`echo ${QUERY_STRING} | cut '-d&' -f2`
  old_Status=`/bin/grep "^spindown" ${SERVICE}`
  value=`echo ${QUERY_STRING} | cut '-d&' -f3`
  echo "$value" > ${SpinTime}
  $replaceFile "${SERVICE}" "$old_Status" "spindown=$new_Status"
 
  /bin/hdparm -S0 /dev/sda >/dev/null 2>&1
  /bin/hdparm -S0 /dev/sdb >/dev/null 2>&1
  
  [ "$new_Status" == "Enable" ] && {
   /bin/hdparm -S${value} /dev/sda >/dev/null 2>&1
   /bin/hdparm -S${value} /dev/sdb >/dev/null 2>&1
   }
  ;;
 Decompression)
  # create temp folder
  /bin/rm -rf ${tempFolder}
  /bin/mkdir ${tempFolder}

  # decompression
  cd ${tempFolder}
  /bin/tar xvf $firmware

  # check firmware
  /bin/cp -af  bootfs.bin test.gz
  /bin/gunzip test.gz
  MountPoint=`/bin/df|/bin/awk '{print $NF}'|/bin/grep "TestFirmware"`
  [ "${MountPoint}" == "" ] || /bin/umount -ld ${tempFolder}/TestFirmware
  [ -d ${tempFolder}/TestFirmware ] || /bin/mkdir ${tempFolder}/TestFirmware
  /bin/mount -o loop ${tempFolder}/test ${tempFolder}/TestFirmware

  NowModel=`/bin/cat /etc/model`
  NewModel=`/bin/cat ${tempFolder}/TestFirmware/etc/model`
  [ "${NowModel}" == "${NewModel}" ] &&\
   echo "success" > ${tempFolder}/model ||\
   echo "fail" > ${tempFolder}/model

  /bin/umount -ld ${tempFolder}/TestFirmware
  ;;
 Kernel_upgrade)
  # upgrade kernel
  cd $tempFolder
  if [ -f uImage.bin ]; then
   new=`md5sum uImage.bin | awk '{print $1}'`
   old=`cat uImage.md5sum | awk '{print $1}'`
   if [ "$new" == "$old" ]; then
    STATUS=`/bin/cat ${tempFolder}/model`
    [ "${STATUS}" == "fail" ] && echo "error" || {
     /bin/flashcp uImage.bin /dev/mtd1
     [ $? -eq 0 ] && echo "-finish-" || echo "error"
     }
   else
    echo "error"
   fi
  else
   echo "no"
  fi
  ;;
 Bootfs_upgrade)
  # upgrade Bootfs
  cd $tempFolder
  if [ -f bootfs.bin ]; then
   new=`md5sum bootfs.bin | awk '{print $1}'`
   old=`cat bootfs.bin.md5sum | awk '{print $1}'`
   if [ "$new" == "$old" ]; then
    STATUS=`/bin/cat ${tempFolder}/model`
    [ "${STATUS}" == "fail" ] && echo "error" || {
     /bin/flashcp bootfs.bin /dev/mtd2
     [ $? -eq 0 ] && echo "-finish-" || echo "error"
     }
   else
    echo "error"
   fi
  else
   echo "no"
  fi
  ;;
 FileSystem_upgrade)
  # upgrade FileSystem
  cd $tempFolder
  if [ -f filesystem.bin ]; then
   new=`md5sum filesystem.bin | awk '{print $1}'`
   old=`cat filesystem.bin.md5sum | awk '{print $1}'`
   if [ "$new" == "$old" ]; then
    STATUS=`/bin/cat ${tempFolder}/model`
    [ "${STATUS}" == "fail" ] && echo "error" || {
     /bin/flashcp filesystem.bin /dev/mtd3
     [ $? -eq 0 ] && echo "-finish-" || echo "error"
     }
   else
    echo "error"
   fi
  else
   echo "no"
  fi
  cd ..
  /bin/rm -rf $tempFolder
  ;;
 SaveConfig)
  date=`date '+%Y-%m-%d_%H-%M'`
  SourceDir=/etc/sysconfig/config
  TargetDir=/root/${date}
  cd /root
  /bin/mkdir -p ${TargetDir}
  /bin/cp -af ${SourceDir}/* ${TargetDir}
  LIST="passwd group shadow"
  for i in $LIST; do
   /bin/rm -rf ${TargetDir}/${i}*
  done
  /bin/tar cjf ${date}.bin ${date} 2>/dev/null
  /bin/mv /root/${date}.bin /var/www
  /bin/rm -rf ${TargetDir}
  echo ${date}.bin
  ;;
 reboot)
  /bin/ls >/dev/null 2>&1
  /bin/reboot
  ;;
 reset)
  /bin/rm -f /etc/sysconfig/config/finish
  SHARE_PATH=/home
  FOLDER=`/bin/find "${SHARE_PATH}" -maxdepth 1 -type d|/bin/tr " " "^"`
  for i in ${FOLDER}; do
   i=`echo ${i}|/bin/tr "^" " "`
   [ "${i}" == "${SHARE_PATH}" ] && continue
   [ "${i}" == "/home/.lpd" ] && continue
   /bin/rm -rf ${i}/.ftpaccess
  done
  ;;
 shutdown)
  /etc/sysconfig/system-script/shutdown &
  ;;
 UpLoadConfig)
  ConfigFile=`echo ${QUERY_STRING}|cut '-d&' -f2`
  ConfigFile=${ConfigFile##*/}
  TargetDir=/etc/sysconfig/config
  /bin/mv /tmp/"${ConfigFile}" /root
  cd /root
  /bin/tar xjf "${ConfigFile}"
  [ $? -eq 0 ] && {
   SourceDir=`echo ${ConfigFile}|/bin/awk -F. '{print $1}'`
   /bin/cp -af /root/${SourceDir}/* ${TargetDir}
   echo "OK"
   } || {
   /bin/rm -rf /root/*
   echo "Not"
   }
  ;;
 CheckDevice)
  Format_File=/tmp/.format
   [ -f $Format_File ] && echo "start" || echo "stop"
  ;; 
 *)
  echo "<script type=text/javascript>location.replace ('/home.htm');</script>"
  ;;
esac

echo "</BODY></HTML>"
