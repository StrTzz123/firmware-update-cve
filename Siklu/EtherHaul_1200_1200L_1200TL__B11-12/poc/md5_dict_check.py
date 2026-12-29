#!/usr/bin/env python3
"""Bounded, targeted dictionary check of the hardcoded backdoor hash in cli.bin
(MD5 d75289f6bd0c25ed270541d5657486fd).  Vendor/product words + common suffixes and
digits 0..9999 for a few bases.  This is informed guessing, not a brute-force search."""
import hashlib
import itertools

TARGET = "d75289f6bd0c25ed270541d5657486fd"
words = ["siklu", "Siklu", "SIKLU", "s1klu", "sk", "etherhaul", "EtherHaul", "eh1200", "EH1200", "1200",
         "root", "toor", "r00t", "admin", "password", "passwd", "debug", "debuglogin", "rootshell", "shell",
         "cavium", "octeon", "support", "master", "secret", "letmein", "test", "default", "manager", "monitor",
         "operator", "guest", "user", "admin123", "root123", "superuser", "super", "rootaccess",
         "RootShellAccess", "athenticate", "authenticate", "sh", "bash", "su", "suroot", "db", "dbg", "su-debug",
         "helpdesk", "techsupport", "maintenance", "factory", "field", "lab", "dev", "haifa", "israel"]
suf = ["", "1", "12", "123", "1234", "12345", "123456", "!", "!!", "#", "$", "?", "_", "-", ".", "0", "00", "000",
       "2", "3", "7", "11", "69", "99", "007", "01", "root", "debug", "dbg", "shell", "sh", "admin", "support",
       "sw", "siklu", "sk", "eh", "eh1200", "lab", "dev", "prod", "beta", "alpha", "test", "pw", "pwd", "pass",
       "password", "secret", "backdoor", "god", "master", "sys", "system", "net", "r00t", "toor"]
pre = ["", "siklu", "Siklu", "SIKLU", "sk", "root", "debug", "dbg", "siklu-", "siklu_", "sk-", "sk_", "sik", "s"]
years = [str(y) for y in range(2005, 2018)]

cands = set()
for w in words:
    cands.add(w)
    for s in suf + years:
        cands.add(w + s)
    for p in pre:
        cands.add(p + w)
    for p, sep in itertools.product(["siklu", "Siklu", "SIKLU", "sk", "root", "debug"], ["", "-", "_", "."]):
        cands.add(p + sep + w)
for base in ["siklu", "Siklu", "SIKLU", "s1klu", "sk", "root", "debug", "rootshell", "etherhaul"]:
    for m in range(0, 10000):
        cands.add(base + str(m))

hit = [c for c in cands if hashlib.md5(c.encode()).hexdigest() == TARGET]
print("target MD5   :", TARGET)
print("candidates   :", len(cands))
print("plaintext hit:", hit)
