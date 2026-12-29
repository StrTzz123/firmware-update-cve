#!/usr/bin/env python3
"""RMCP / IPMI 2.0 (RMCP+) credential probe, stdlib only.

Lab use against the emulated device only (QEMU slirp hostfwd on 127.0.0.1).

What it does, per credential under test:
  1. ASF presence ping                       -> RMCP presence pong
  2. RMCP+ Open Session Request (suite 3)    -> Open Session Response status
  3. RAKP Message 1 (user name + HMAC-SHA1 keyed with the password)
                                             -> RAKP Message 2 status code
     status 0x00  = the BMC accepted the password for that user name
     status != 0  = rejected (0x0D unauthorised name, 0x0F integrity/...)
  4. RAKP Message 3 / 4 + authenticated "Get Device ID" (only when RAKP 2
     succeeded) -> completion code of the IPMI command

usage: rmcp_probe.py <host> <udp-port> [--ping-only] [--full]
Exit code: 0 if the peer answered, 2 on a transport error, 3 on usage error.
"""
import hashlib, hmac, os, socket, struct, sys, time

PRIV_ADMIN = 0x04
RAKP2_STATUS = {
    0x00: "no errors (credentials accepted)",
    0x01: "insufficient resources to create a session",
    0x02: "invalid session ID", 0x03: "invalid payload type",
    0x04: "invalid authentication algorithm", 0x05: "invalid integrity algorithm",
    0x06: "no matching cipher suite", 0x07: "illegal or unrecognized parameter",
    0x08: "timeout while processing command", 0x09: "illegal parameter combination",
    0x0D: "unauthorized name", 0x0E: "unauthorized role or privilege level",
    0x0F: "insufficient privilege level", 0x10: "illegal privilege level",
    0x11: "cannot validate name (no K_UID for this user)",
    0x13: "confidentiality/algorithm not available",
    0x14: "no cipher suite with requested security properties for user",
    0x15: "cipher suite requested but not enabled for user",
    0x16: "cannot generate RAKP key (K_BMC or K_UID)",
    0x1F: "RAKP message 1 integrity check failed / other",
}


def hm(k, m):
    return hmac.new(k, m, hashlib.sha1).digest()


def k_uid(user, password):
    """IPMI 2.0 13.28: K_UID = HMAC-SHA1(password padded to 16 bytes, user name)."""
    return hm(password.encode().ljust(16, b"\0")[:16], user.encode())


def kexchange_input(csid, msid, crand, mrand, guid, priv, user):
    u = user.encode()
    return (struct.pack(">II", csid, msid) + crand + mrand + guid
            + bytes([priv, len(u)]) + u)


class Peer:
    def __init__(self, host, port, timeout=float(__import__("os").environ.get("RMCP_TIMEOUT", "45"))):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.settimeout(timeout)
        self.addr = (host, port)

    def close(self):
        self.s.close()

    def xchg(self, cls, ptype, payload, sid=0, flags=0):
        if cls == 6:      # ASF: RMCP header (4) + ASF header (IANA 4542) + data
            pkt = bytes([6, 0, 0xFF, 6]) + payload
        else:             # IPMI/RMCP+: RMCP header + session id + payload type/flags + length
            hdr = bytes([6, 0, 0xFF, cls, 0x06, (ptype & 0x3F) | flags])   # RMCP+ (auth type 06h)
            if len(payload) < 255:
                pkt = hdr + bytes([len(payload)]) + payload
            else:
                pkt = hdr + b"\xff" + struct.pack(">I", len(payload))[1:] + payload
        self.s.sendto(pkt, self.addr)
        data, _ = self.s.recvfrom(8192)
        return data


def ping(p):
    # ASF Presence Ping: IANA 4542 (network order), type 0x80, tag, reserved, IPMI supported
    try:
        d = p.xchg(6, 0x80, bytes([0x00, 0x00, 0x11, 0xBE, 0x80, 0, 0, 0x81]))
    except socket.timeout:
        return False, b""
    ok = len(d) >= 12 and d[0] == 6 and d[3] == 6 and d[4:8] == bytes([0x00, 0x00, 0x11, 0xBE]) and d[8] == 0x40
    return ok, d


def open_session(p, auth, integ, conf, csid):
    payload = struct.pack(">BBH", 0, PRIV_ADMIN, 0) + struct.pack(">I", csid) + bytes([auth, integ, conf])
    d = p.xchg(7, 0x10, payload)
    if d[3] != 7 or (d[5] & 0x3F) != 0x11:
        return None, d
    pl = d[10:]
    r = {"tag": pl[0], "status": pl[1], "priv": pl[2], "csid": struct.unpack(">I", pl[5:9])[0],
         "msid": struct.unpack(">I", pl[9:13])[0], "suite": (pl[13], pl[14], pl[15])}
    return r, d


def rakp1(p, csid, msid, user, password, bad_code=False):
    crand = os.urandom(16)
    u = user.encode()
    body = bytes([0]) + struct.pack(">I", msid) + crand + bytes([PRIV_ADMIN, len(u)]) + u
    kuid = k_uid(user, password)
    # RAKP 1: managed-system random number and GUID are zero-filled in the HMAC input
    code = hm(kuid, kexchange_input(csid, msid, crand, b"\0" * 16, b"\0" * 16, PRIV_ADMIN, user))
    if bad_code:
        code = b"\0" * 20
    d = p.xchg(7, 0x12, body + code)
    return {"crand": crand, "kuid": kuid, "user": user, "resp": d}


def parse_rakp2(d):
    if d[3] != 7 or (d[5] & 0x3F) != 0x13 or len(d) < 10 + 58:
        return None
    pl = d[10:]
    return {"tag": pl[0], "status": pl[1], "csid": struct.unpack(">I", pl[2:6])[0],
            "mrand": pl[6:22], "guid": pl[22:38], "code": pl[38:58]}


def rakp3_and_devid(p, csid, r2, kx):
    """Best-effort completion of the session plus one authenticated IPMI command."""
    mrand, guid = r2["mrand"], r2["guid"]
    msid = kx["msid"]
    k1 = hm(kx["kuid"], kx["crand"] + mrand)          # 13.32
    k2 = os.urandom(20)                               # console-generated
    sik = bytes(a ^ b for a, b in zip(k1, k2))
    kg = hm(sik, kexchange_input(csid, msid, kx["crand"], mrand, guid, PRIV_ADMIN, kx["user"]))
    # K2 encrypted with AES-CBC-128 (key = K1[:16], IV = console session id + zeros)
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        enc = Cipher(algorithms.AES(k1[:16]), modes.CBC(struct.pack(">I", csid) + b"\0" * 12)).encryptor()
        plain = k2 + b"\x01" + bytes([1])             # pad + pad length
        enc_k2 = enc.update(plain.ljust(32, b"\0")) + enc.finalize()
    except Exception as e:  # noqa
        return {"error": "no AES implementation on the probe host: %s" % e}
    head = struct.pack(">I", csid) + bytes([0x05, 0x00, 0x00, PRIV_ADMIN, 0x00, 0x00, 0x00])
    d = p.xchg(7, 0x14, bytes([0]) + head + enc_k2 + hm(kg, head), sid=msid)
    out = {"rakp4_raw": d.hex()}
    if (d[5] & 0x3F) == 0x15 and len(d) >= 10 + 29:
        pl = d[10:]
        out["rakp4_status"] = pl[1]
        out["rakp4_uid"] = pl[6]
    if out.get("rakp4_status") != 0:
        return out
    # authenticated IPMI message: Get Device ID (NetFn 6, Cmd 1), HMAC-SHA1-96 integrity
    ipmi = bytes([0x20, 0x06, 0x00, 0x10, 0x08, 0x00, 0x00]) + struct.pack(">II", msid, 1) + bytes([0x01])
    ipmi = ipmi[:2] + bytes([(-sum(ipmi[:2])) & 0xFF]) + ipmi[3:]
    ipmi += bytes([(-sum(ipmi[3:])) & 0xFF])
    pad = b"\xff" * 12
    trailer = pad + bytes([12, 0x07])
    length = len(ipmi + trailer) + 12
    auth = hm(kg, bytes([0x80]) + struct.pack(">II", msid, 1) + bytes([length]) + ipmi + trailer)[:12]
    d = p.xchg(7, 0x00, ipmi + trailer + auth, sid=msid, flags=0x80)
    out["devid_raw"] = d.hex()
    if len(d) > 10 + 17 and (d[5] & 0x3F) == 0x00:
        body = d[10:]
        out["devid_netfn"] = body[1] >> 2
        out["devid_cmd"] = body[15]
        out["devid_cc"] = body[16]
    return out


def test_credential(p, user, password, label, full=False, bad_code=False):
    csid = struct.unpack(">I", os.urandom(4))[0] or 1
    r, raw = open_session(p, 1, 1, 1, csid)
    print("  Open Session Request (suite auth=HMAC-SHA1 integ=HMAC-SHA1-96 conf=AES-CBC-128, priv=administrator)")
    if r is None:
        print("  -> unexpected reply: %s" % raw.hex())
        return
    print("  <- Open Session Response: status=0x%02x managed_system_session_id=0x%08x suite=%s" % (r["status"], r["msid"], r["suite"]))
    if r["status"] != 0:
        return
    kx = rakp1(p, csid, r["msid"], user, password, bad_code)
    r2 = parse_rakp2(kx["resp"])
    print("  RAKP Message 1: user_name='%s' auth_code=HMAC-SHA1(K_UID(%s), ...)%s" % (user, label, " [all-zero code]" if bad_code else ""))
    if r2 is None:
        print("  <- unexpected reply: %s" % kx["resp"].hex())
        return
    expect = hm(kx["kuid"], kexchange_input(csid, r["msid"], kx["crand"], r2["mrand"], r2["guid"], PRIV_ADMIN, user))
    print("  <- RAKP Message 2: status=0x%02x (%s); RAKP2 auth code matches K_UID(%s): %s" % (
        r2["status"], RAKP2_STATUS.get(r2["status"], "other error"), label, hmac.compare_digest(expect, r2["code"])))
    if r2["status"] == 0 and full:
        out = rakp3_and_devid(p, csid, r2, dict(kx, msid=r["msid"]))
        print("  RAKP Message 3/4: status=%s console_user_id=%s; Get Device ID -> netfn=0x%02x cmd=0x%02x completion_code=0x%02x" % (
            out.get("rakp4_status"), out.get("rakp4_uid"), out.get("devid_netfn", 0), out.get("devid_cmd", 0), out.get("devid_cc", 0xFF)))
        if "error" in out:
            print("  (%s)" % out["error"])


def legacy_none_activate(p):
    """IPMI 1.5 'none' authentication: Activate Session with auth type none."""
    req = bytes([0x20, 0x06, 0, 0x10, 0x08, 0x00, 0x00]) + struct.pack(">I", 0)
    req += bytes([0x3A, 0x00, PRIV_ADMIN]) + b"\0" * 16 + struct.pack(">II", 0x11223344, 0)
    req = req[:2] + bytes([(-sum(req[:2])) & 0xFF]) + req[3:]
    req += bytes([(-sum(req[3:])) & 0xFF])
    try:
        d = p.xchg(7, 0x00, req)
    except socket.timeout:
        print("  <- no reply")
        return
    print("  <- raw reply: %s" % d.hex())
    if len(d) > 10 and d[3] == 7:
        body = d[10:]
        i = body.find(bytes([0x3A]))
        if i >= 0 and i + 1 < len(body):
            print("  <- Activate Session completion code = 0x%02x (%s)" % (
                body[i + 1], "SESSION GRANTED without authentication" if body[i + 1] == 0 else "rejected"))


def main():
    args = sys.argv[1:]
    ping_only = "--ping-only" in args
    full = "--full" in args
    pos = [a for a in args if not a.startswith("--")]
    if len(pos) != 2:
        print(__doc__)
        return 3
    host, port = pos[0], int(pos[1])
    p = Peer(host, port)
    print("[rmcp_probe] target %s:%d/udp  %s" % (host, port, time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime())))
    ok, d = False, b""
    for attempt in range(1, 7):
        try:
            ok, d = ping(p)
        except socket.timeout:
            ok, d = False, b""
        if ok:
            break
        print("  (no pong within %ds, attempt %d/6 - retrying)" % (p.s.gettimeout(), attempt))
    if not ok or ping_only:
        p.close()
        return 0 if ok else 2
    for user, pw in [("admin", "admin"), ("admin", "wrong-password"), ("admin", "raritan"),
                     ("operator", "operator"), ("", ""), ("user", "user")]:
        print("[RMCP+] credential under test: user='%s' password='%s'" % (user, pw))
        try:
            test_credential(p, user, pw, "pw=" + pw, full=full and user == "admin" and pw == "admin")
        except socket.timeout:
            print("  <- timeout (no reply)")
    try:
        r, raw = open_session(p, 0, 0, 0, struct.unpack(">I", os.urandom(4))[0] or 1)
    except socket.timeout:
        r, raw = None, b""
    if r is None:
        print("[cipher suite 0 (no auth / no integrity / no confidentiality)] Open Session Response: none/invalid (%s)" % raw.hex())
    else:
        print("[cipher suite 0 (no auth / no integrity / no confidentiality)] Open Session Response status=0x%02x (%s)" % (
            r["status"], "ACCEPTED" if r["status"] == 0 else "rejected"))
    print("[IPMI 1.5 legacy, authentication type NONE]")
    try:
        legacy_none_activate(p)
    except socket.timeout:
        print("  <- timeout (no reply)")
    p.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
