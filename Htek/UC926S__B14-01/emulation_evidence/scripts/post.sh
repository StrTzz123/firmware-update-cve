echo "--- post: log grep"
grep -n -i "upgrade\|abyss\|rom \|web\|civet\|listen\|http\|check" /tmp/voip.log | cut -c1-200 | tail -40
