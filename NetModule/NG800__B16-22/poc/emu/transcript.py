#!/usr/bin/env python3
"""Render the annotated Telnet transcript written by emu_login.py into a readable, terminal-like text.

usage: python3 transcript.py <name.txt>
Input lines (written live by the driver):
    <ISO time> >> b'...'   (note)   server -> client bytes, IAC negotiation removed, nothing else changed
    <ISO time> << b'...'   (note)   bytes sent by the client
    <ISO time> <free text>          driver notes (connect, results)
Output: the server text with CRLF shown as line breaks and ANSI colour codes dropped; every send is
printed as an indented `>> sent "..."` line. No content is added or removed.
"""
import ast, re, sys

RX_TX = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[+-]\d\d:\d\d (>>|<<) (b'(?:[^'\\]|\\.)*'|b\"(?:[^\"\\]|\\.)*\")(  \(.*\))?$")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def render(path):
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        m = RX_TX.match(line)
        if not m:
            if line.strip():
                out.append(f"[{line[11:19]}] {line[26:]}")
            continue
        ts, direction, lit, note = m.groups()
        data = ast.literal_eval(lit)
        if direction == "<<":
            out.append(f'[{ts[11:]}]   >> sent {data!r}{note or ""}')
            continue
        text = data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
        text = ANSI.sub("", text)
        parts = text.split("\n")
        if parts and parts[-1] == "" and text.endswith("\n"):
            parts.pop()                     # terminating line break only
        for i, ln in enumerate(parts):
            out.append(f"[{ts[11:]}] {ln}" if i == 0 else f"         {ln}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(sys.argv[1]))
