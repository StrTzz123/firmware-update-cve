"""Compare the HTTP entity bodies with the vendor skin.tar in the extracted rootfs."""
import hashlib, json, sys, tarfile
from pathlib import Path
root, out = map(Path, sys.argv[1:])
run = json.loads((out / "run.json").read_text())
items = {"index.html","styles/bootstrap.min.css","styles/ui_style.css","ptmp-master.js"}
count = 0
seen = set()
print("path\tbody_bytes\tarchive_bytes\tequal\tsha256_http_body\tsha256_archive_member")
with tarfile.open(root / "usr/www/skin.tar") as skin:
    for probe in run["curl"]:
        path = probe["path"]
        name = path[1:].partition("?")[0]
        if probe["port"] != 80 or name not in items:
            continue
        data = (out / probe["file"]).read_bytes()
        hdr, sep, body = data.partition(b"\r\n\r\n")
        saved = skin.extractfile(name).read()
        ok = bool(sep and hdr.startswith(b"HTTP/1.1 200 ") and probe["rc"] == 0 and body == saved)
        print(path, len(body), len(saved), ok, hashlib.sha256(body).hexdigest(), hashlib.sha256(saved).hexdigest(), sep="\t")
        if ok:
            seen.add(name)
            count += 1
sys.exit(0 if seen==items and count==5 else 1)
