#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '[lab] start secondary serial observer, exec stock /sbin/init'
/bin/sh /lab/observe </dev/null >/lab/ttyS1 2>&1 &
exec /sbin/init
