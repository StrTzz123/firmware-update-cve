set -eu
python out/sparse.py
for img in _work/*.img; do
    dest=${img%.img}
    file "$img"
    mkdir "$dest"
    debugfs -R "rdump / $dest" "$img"
done
