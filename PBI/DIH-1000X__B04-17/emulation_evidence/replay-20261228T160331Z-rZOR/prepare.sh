set -eu
w=$PWD/_work
r=$w/rootfs
mkdir -p "$r/usr/local/bin"
for i in jdk tomcat; do mv "$w/trees/$i/$i" "$r/usr/"; done
mv "$w/trees/6000V/6000V" "$r/usr/tomcat/webapps/"
for i in sdk mserver mserver-rtsp; do mv "$w/trees/$i/$i" "$r/usr/local/"; done
install -m 755 "$w/payload/pbi_app_daemon.sh" "$r/usr/local/bin/"
{
file -L sample.fw
cat out/sample.sha256 out/payload.log
echo '== Bundled executables and ELF headers (installed paths) =='
for f in "$r/usr/jdk/bin/java" "$r/usr/jdk/lib/amd64/server/libjvm.so" "$r/usr/local/mserver/objs/srs" "$r/usr/local/mserver-rtsp/rtsp" "$r/usr/local/sdk/"*; do
    file "$f"
    readelf -h "$f"
    readelf -d "$f" | grep -E 'NEEDED|RPATH|RUNPATH' || :
done
file "$r/usr/tomcat/bin/startup.sh" "$r/usr/tomcat/bin/catalina.sh" "$r/usr/tomcat/webapps/6000V/WEB-INF/web.xml"
echo '== Payload and installation layout before the addition of a guest OS =='
(cd "$w"; find payload rootfs -printf '%y %m %s %p %l\n' | LC_ALL=C sort -k4)
} >out/layout.txt 2>&1
