#!/usr/bin/env python3
"""Build shot.py specs from real javap / console text.

usage: mkshot.py <spec.json> <out.png> "<title>" [--sep "..."] [--text] RANGES...
  RANGES   = <file>:<first>-<last>      line range (1-based, inclusive) of a real text file
  --hl     = <file>:<first>-<last>      absolute file lines to box in red
  --sep    = text printed between non-adjacent excerpts (default "        ...")
  --text   = plain text (no syntax lexer); default lexer is "text" anyway for javap output
Whitespace inside lines is only collapsed (runs of blanks before a '//' comment); nothing else
is edited, so every displayed line is verbatim from the firmware evidence file.
"""
import json
import re
import sys


def main():
    a = sys.argv[1:]
    spec_path, out, title = a[0], a[1], a[2]
    a = a[3:]
    sep = "        ..."
    ranges, hls = [], []
    while a:
        if a[0] == "--sep":
            sep = a[1]; a = a[2:]
        elif a[0] == "--text":
            a = a[1:]
        elif a[0] == "--hl":
            hls.append(a[1]); a = a[2:]
        else:
            ranges.append(a[0]); a = a[1:]

    def parse(r):
        f, ln = r.rsplit(":", 1)
        s, _, e = ln.partition("-")
        return f, int(s), int(e or s)

    cache = {}
    def lines_of(f):
        if f not in cache:
            raw = open(f, "rb").read().replace(b"\r\n", b"\n").replace(b"\r", b"")   # serial-console CR endings
            cache[f] = raw.decode("utf8", "replace").split("\n")
        return cache[f]

    out_lines, absno = [], []          # displayed text, absolute (file, line) of each displayed line
    prev_end = None
    for r in ranges:
        f, s, e = parse(r)
        src = lines_of(f)
        if prev_end is not None and not (prev_end[0] == f and prev_end[1] + 1 == s):
            out_lines.append(sep); absno.append(None)
        for i in range(s, e + 1):
            line = src[i - 1]
            line = re.sub(r" {3,}(//)", r"  \1", line)
            out_lines.append(line.rstrip()); absno.append((f, i))
        prev_end = (f, e)
    hl = []
    for r in hls:
        f, s, e = parse(r)
        for n, x in enumerate(absno):
            if x and x[0] == f and s <= x[1] <= e:
                hl.append(n + 1)
    code = "\n".join(out_lines) + "\n"
    spec = {"output": out, "lang": "text", "start_line": 1, "hl_lines": hl, "title": title, "code": code}
    json.dump(spec, open(spec_path, "w"), indent=1)
    print("lines", len(out_lines), "hl", len(hl), "->", spec_path)


if __name__ == "__main__":
    main()
