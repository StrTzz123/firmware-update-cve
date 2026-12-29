import pathlib,re,zlib
r=pathlib.Path('_work/rootfs')
s=zlib.decompress(pathlib.Path('_work/zImage').read_bytes()[17127-192:],31)
print('== strings from embedded zImage gzip stream at firmware offset 17127 ==')
for l in re.findall(br'[ -~]{8,}',s):
 if re.search(br'^Linux version 3|Marvell.*[Aa]rmada',l): print(l.decode())
for name,pattern in [
 ('etc/inittab',r'^[^#\s]'),
 ('etc/rc.sh',r'^([^#\s]|\s*\$)'),
 ('usr/local/modules/script/system_init',r'^(?:mtd_check|.*\b(?:lighty_ssl|lighty start|xmldb -n|ip.sh booting|mac_read|hdVerify|rtc -b|system_daemon|touch /tmp/boot_finished)\b|.*image.cfs|.*default_lighttpd.conf|ln -s  /usr/local/modules/web/pages)'),
 ('usr/local/modules/web/config/default_lighttpd.conf',r'^(?:server.port|server.document-root|index-file.names|fastcgi.server)')]:
 print('== /'+name+' ==')
 for n,line in enumerate((r/name).read_text(errors='replace').splitlines(),1):
  if re.search(pattern,line): print(n,line)
