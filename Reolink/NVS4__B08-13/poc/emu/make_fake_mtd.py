#!/usr/bin/env python3
"""Turn the output of fdt_mtd_table.py --mtd into the /proc/mtd text with the device's
own numbering (loader = mtd0 ... download = mtd11, "all" = mtd12).

  make_fake_mtd.py <in.txt> <out.txt>
"""
import re
import sys

rows = [l for l in open(sys.argv[1]).read().split("\n") if l.startswith("mtd")]
by_name = {re.search(r'"(.*)"$', r).group(1): r for r in rows}
order = ["loader", "fdt", "fdt.restore", "uboot", "uenv", "kernel", "rootfs", "app",
         "param", "logo", "sp", "download", "all"]
assert set(order) == set(by_name), (set(order) ^ set(by_name))
with open(sys.argv[2], "w") as f:
    f.write("dev:    size   erasesize  name\n")
    for i, name in enumerate(order):
        f.write(re.sub(r"^mtd\d+:", "mtd%d:" % i, by_name[name]) + "\n")
