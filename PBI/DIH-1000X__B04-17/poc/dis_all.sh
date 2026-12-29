#!/bin/bash
# Disassemble the classes of the upgrade chain (no JDK needed; poc/jdis.py).
# usage: bash poc/dis_all.sh <6000V/WEB-INF/classes dir> <outdir>
set -eu
classes=$1
d=$2
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$d"
for rel in \
  com/pbi/system/service/impl/SystemServiceImpl.class \
  com/pbi/system/util/UpgradeFileDecodeUtils.class \
  com/pbi/base/util/ShellUtils.class \
  com/pbi/system/constroller/SystemConstroller.class \
  com/pbi/system/manager/impl/SystemManagerImpl.class \
  com/pbi/user/interceptor/UserInterceptor.class \
  com/pbi/user/constroller/UserConstroller.class \
  com/pbi/user/manager/impl/UserManagerImpl.class \
  com/pbi/base/fileupload/CustomMultipartResolver.class; do
  n=$(basename "$rel" .class)
  python3 -I "$here/jdis.py" "$classes/$rel" > "$d/$n.txt"
done
wc -l "$d"/*.txt
