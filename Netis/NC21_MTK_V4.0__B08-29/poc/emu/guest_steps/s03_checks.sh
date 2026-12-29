for f in official restamped crafted_fwtool crafted_full no_metadata; do
  echo "=== sysupgrade -T /tmp/$f.bin"
  sysupgrade -T /tmp/$f.bin
  echo "rc=$?"
done
