echo '=== B11 SERVICE LOGS ==='
for f in /b11/*.log; do
    [ -e "$f" ] || continue
    echo "=== $f ==="
    tail -n 35 "$f"
done
echo '=== B11 END SERVICE LOGS ==='
