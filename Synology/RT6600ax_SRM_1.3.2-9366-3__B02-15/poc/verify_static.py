#!/usr/bin/env python3
"""Static re-verification of B02-15 against the real firmware file (read-only, stdlib only).

usage: verify_static.py <firmware.pat> <work_dir>
Outputs (in <work_dir>): static_facts.txt, pkgs/<deb>, ctrl/<pkg>/..., pocsu/smallupd@ter ...
"""
import sys, os, gzip, tarfile, io, struct, hashlib, re, lzma, datetime

fw, W = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(W, 'pkgs'), exist_ok=True)
os.makedirs(os.path.join(W, 'ctrl'), exist_ok=True)
os.makedirs(os.path.join(W, 'bin'), exist_ok=True)
out = open(os.path.join(W, 'static_facts.txt'), 'w')


def p(*a):
    s = ' '.join(str(x) for x in a)
    out.write(s + '\n')
    print(s)


raw = open(fw, 'rb').read()
p('firmware      :', fw)
p('size          :', len(raw))
p('sha256        :', hashlib.sha256(raw).hexdigest())
p('magic         :', raw[:4].hex(), '(gzip)' if raw[:2] == b'\x1f\x8b' else '(NOT gzip)')
tarbytes = gzip.decompress(raw)
p('gunzipped size:', len(tarbytes))

# ---- tar: walk 512-byte headers by hand to locate the end-of-archive marker
off = 0
members = []
data_of = {}
while True:
    hdr = tarbytes[off:off + 512]
    if len(hdr) < 512 or hdr == b'\0' * 512:
        break
    name = hdr[:100].rstrip(b'\0').decode()
    size = int(hdr[124:136].rstrip(b'\0 ').decode() or '0', 8)
    typ = hdr[156:157]
    data = tarbytes[off + 512:off + 512 + size]
    members.append((name, size, typ.decode()))
    data_of[name] = data
    off += 512 + ((size + 511) // 512) * 512
end_marker = off
# count trailing zero blocks / bytes
tail = tarbytes[end_marker:]
nz = len(tail.rstrip(b'\0'))
p('tar members   :', len(members))
for n, s, t in members:
    p('   %-70s %9d %s' % (n, s, t))
p('first zero block offset (end-of-archive marker):', end_marker)
p('bytes after marker:', len(tail), ' non-zero bytes in tail:', nz, ' tar size mod 1024 - 1020... block-aligned tail zeros:', tail == b'\0' * len(tail))
p('has "signature" member:', any('signature' in n.lower() or n.lower().endswith(('.asc', '.sig', '.sign')) for n, _, _ in members))


def parse_ar(d):
    assert d[:8] == b'!<arch>\n', d[:8]
    o = 8
    res = []
    while o + 60 <= len(d):
        name = d[o:o + 16].decode('latin1').rstrip()
        size = int(d[o + 48:o + 58].decode().strip())
        res.append((name, d[o + 60:o + 60 + size]))
        o += 60 + size + (size & 1)
    return res


def pgp_packets(d):
    """Minimal OpenPGP packet parser for a (possibly armoured) signature blob."""
    if d.lstrip().startswith(b'-----BEGIN'):
        body = d.replace(b'\r', b'')
        body = b''.join(l for l in body.split(b'\n') if not l.startswith(b'-----') and not l.startswith(b'Version') and not l.startswith(b'Comment') and not l.startswith(b'Hash') and not l.startswith(b'Charset') and l.strip() != b'')
        import base64
        d = base64.b64decode(body)
    o = 0
    res = []
    while o < len(d):
        c = d[o]
        if c & 0x80 == 0:
            break
        if c & 0x40:
            t = c & 0x3f
            o += 1
            l = 0
            while True:
                b = d[o]
                o += 1
                l = l * 256 + (b & 0x7f)
                if not b & 0x80:
                    break
                if l > 8192:
                    l = 0
                    break
            if l == 0:
                l = len(d) - o
        else:
            t = (c >> 2) & 0x0f
            lt = c & 3
            o += 1
            l = int.from_bytes(d[o:o + (1 << lt)], 'big')
            o += (1 << lt)
        res.append((t, d[o:o + l]))
        o += l
    return res


deb_members_table = []
for n, s, t in members:
    if not n.endswith('.deb'):
        continue
    d = data_of[n]
    open(os.path.join(W, 'pkgs', n), 'wb').write(d)
    ar = parse_ar(d)
    names = [a[0].rstrip('/') for a in ar]
    md = dict(ar)
    deb_members_table.append((n, s, names))
    ctrl_tgz = None
    for k in ('control.tar.gz', 'control.tar.xz', 'control.tar'):
        if k in md:
            ctrl_tgz = md[k]
    tf = tarfile.open(fileobj=io.BytesIO(ctrl_tgz), mode='r:*')
    pkgname = version = arch = origin = None
    scripts = []
    cdir = os.path.join(W, 'ctrl', n[:-4])
    os.makedirs(cdir, exist_ok=True)
    for m in tf:
        if not m.isfile():
            continue
        cd = tf.extractfile(m).read()
        open(os.path.join(cdir, os.path.basename(m.name)), 'wb').write(cd)
        if m.name.endswith('control'):
            for line in cd.decode('utf-8', 'replace').splitlines():
                mm = re.match(r'^(Package|Version|Architecture|Origin|Maintainer):\s*(.*)$', line)
                if mm:
                    if mm.group(1) == 'Package':
                        pkgname = mm.group(2)
                    elif mm.group(1) == 'Version':
                        version = mm.group(2)
                    elif mm.group(1) == 'Architecture':
                        arch = mm.group(2)
                    elif mm.group(1) == 'Origin':
                        origin = mm.group(2)
        if os.path.basename(m.name) in ('preinst', 'postinst', 'prerm', 'postrm'):
            scripts.append(os.path.basename(m.name))
    sig = ''
    if '_gpgorigin' in md:
        pk = pgp_packets(md['_gpgorigin'])
        desc = []
        for pt, body in pk:
            if pt == 2:
                ver, sigtype, pubalgo, hashalgo = body[0], body[1], body[2], body[3]
                hashed_len = int.from_bytes(body[4:6], 'big')
                h = body[6:6 + hashed_len]
                # walk the hashed subpackets (RFC 4880 §5.2.3.1): type 2 = signature creation time
                ts = None
                k = 0
                while k + 1 < len(h):
                    ln = h[k]
                    k += 1
                    if ln >= 192 and ln <= 223:
                        ln = ((ln - 192) << 8) + h[k] + 192
                        k += 1
                    elif ln == 255:
                        ln = int.from_bytes(h[k:k + 4], 'big')
                        k += 4
                    stype = h[k]
                    if stype == 2:
                        ts = int.from_bytes(h[k + 1:k + 5], 'big')
                    k += ln
                # issuer subpacket
                issuer = None
                o = 6 + hashed_len
                unhashed_len = int.from_bytes(body[o:o + 2], 'big')
                u = body[o + 2:o + 2 + unhashed_len]
                j = 0
                while j < len(u):
                    ln = u[j]
                    hl = 1
                    if ln >= 192:
                        if ln <= 223:
                            ln = ((ln - 192) << 8) + u[j + 1] + 192
                            hl = 2
                        elif ln == 255:
                            ln = int.from_bytes(u[j + 1:j + 5], 'big')
                            hl = 5
                        else:
                            ln = 1 << (ln & 0x1f) if False else (1 << (ln & 0x1f))
                            hl = 2
                    if j + hl < len(u) and (u[j + hl] & 0x7f) == 16:
                        issuer = u[j + hl + 1:j + hl + 1 + ln - 1][-8:].hex()
                    j += hl + ln
                desc.append('v%d sigtype=%d pubalgo=%d hashalgo=%d hashed_len=%d signed=%s issuer=%s' % (
                    ver, sigtype, pubalgo, hashalgo, hashed_len,
                    datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat() if ts else '?', issuer))
            elif pt == 1:
                desc.append('one-pass(sig)')
            else:
                desc.append('pkt%d(len=%d)' % (pt, len(body)))
        sig = ' ; '.join(desc)
    p('DEB %-58s ar=%s' % (n, ','.join(names)))
    p('      Package=%s Version=%s Arch=%s Origin=%s scripts=%s' % (pkgname, version, arch, origin, scripts))
    p('      _gpgorigin: %d bytes  %s' % (len(md.get('_gpgorigin', b'')), sig))

p('debs with _gpgorigin: %d / %d' % (sum(1 for _, _, nm in deb_members_table if '_gpgorigin' in nm), len(deb_members_table)))

# ---- smallupd@ter + configupdate out of smallupdate deb
for n, s, t in members:
    if n.startswith('smallupdate_') and n.endswith('.deb'):
        md = dict(parse_ar(data_of[n]))
        data_key = [k for k in md if k.startswith('data.tar')][0]
        rawdt = md[data_key]
        if data_key.endswith('.xz'):
            rawdt = lzma.decompress(rawdt)
        tf = tarfile.open(fileobj=io.BytesIO(rawdt), mode='r:')
        for m in tf:
            p('smallupdate data member: %-24s size=%d mode=%o' % (m.name, m.size, m.mode))
            if m.isfile():
                b = tf.extractfile(m).read()
                open(os.path.join(W, 'bin', os.path.basename(m.name)), 'wb').write(b)
                p('      sha256', hashlib.sha256(b).hexdigest(), 'elf', b[:4] == b'\x7fELF', 'class64', b[4] == 2, 'machine', int.from_bytes(b[18:20], 'little'), '(183=AArch64)')

# ---- DSM-Security.json
import json
for n, s, t in members:
    if n.endswith('.json'):
        j = json.loads(data_of[n])
        p('JSON', n, 'top-level keys:', sorted(j.keys()))
        for st in sorted(j['smallupdate'], key=lambda kv: str(kv.get('version'))):
            ver = st.get('version')
            p('   stage', ver, 'keys', sorted(st.keys()), 'restart', st.get('restart'), 'n_proj', len(st.get('proj', [])))
            keys = set()
            for pr in st.get('proj', []):
                keys |= set(pr.keys())
            p('      proj entry keys:', sorted(keys))
        blob = data_of[n]
        p('   contains hash-like fields:', bool(re.search(rb'"(sha256|md5|sha1|checksum|hash|signature|sig)"', blob, re.I)))
out.close()
