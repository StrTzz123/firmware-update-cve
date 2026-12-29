#!/bin/sh
echo "Content-type: text/html"
echo ""
echo "<HTML><HEAD><TITLE>Copyright: Conceptronic 2009</TITLE></HEAD><BODY>"

. /usr/libexec/modules/modules.conf
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH

ConfigPath=/etc/sysconfig/config
WEBMASTER=${ConfigPath}/webmaster.conf
IDLETIME=${ConfigPath}/idletime.conf

Security=`echo ${QUERY_STRING}|/bin/awk -F\& '{print $NF}'`
[ "$Security" == "Conceptronic2009" ] || {
 echo "<script type=text/javascript>document.cookie = \"2L:\";</script>"
 echo "<script type=text/javascript>location.replace ('/login.htm');</script>"
 return
 }

func=`echo ${QUERY_STRING}|cut '-d&' -f1`
case ${func} in
 webmaster)
  /bin/cat ${WEBMASTER}
  ;;
 IdleTime)
  /bin/cat ${IDLETIME}
  ;;
 *)
  echo "<script type=text/javascript>location.replace ('/home.htm');</script>"
  ;;
esac

echo "</BODY></HTML>"
