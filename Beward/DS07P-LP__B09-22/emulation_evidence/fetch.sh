set -eu
mkdir -p _work/packages _work/deb
while read -r url; do
  f="_work/packages/${url##*/}"
  echo "$url"
  curl -q -fLsS --retry 2 --max-time 45 -o "$f" "$url"
  test "$(dpkg-deb -f "$f" Architecture)" = armel
done <out/packages.urls
if test -s out/packages.sha256; then sha256sum -c out/packages.sha256; else sha256sum _work/packages/*.deb >out/packages.sha256; fi
for f in _work/packages/*.deb; do dpkg-deb -x "$f" _work/deb; done
