"""Recompute the 'signature' of the official MFI image inside the LANCOM .upx container.
The image is file[0xD80 : 0xD80 + image_size]; its signature TLV (type 1) sits at +0x5C
and carries sig_len (u32) + the digest at +0x68.  mscc_vimage_validate() hashes
image[0:sig_ptr] || 0^sig_len || image[sig_ptr+sig_len : image_size] and compares."""
import sys, hashlib, struct
d = open(sys.argv[1], 'rb').read()
BASE = 0xD80
hdr = d[BASE:BASE + 0x5c]
magic1, magic2, ver, hdrlen, image_size = struct.unpack_from('<IIIII', hdr, 0)
sig_type, = struct.unpack_from('<I', hdr, 0x58)
tlv_type, tlv_len, sig_len = struct.unpack_from('<III', d, BASE + 0x5c)
sig_ptr = 0x5c + 12
img = d[BASE:BASE + image_size]
digest = img[sig_ptr:sig_ptr + sig_len]
m = hashlib.md5()
m.update(img[:sig_ptr]); m.update(b'\0' * sig_len); m.update(img[sig_ptr + sig_len:image_size])
print("MFI image at file offset 0x%X: magic %08x/%08x, hdrlen 0x%x, image_size 0x%x (%d bytes)" % (BASE, magic1, magic2, hdrlen, image_size, image_size))
print("header +0x58 signature_type = %d   (1 = keyless MD5, 2 = RSA-SHA256, 3 = RSA-SHA512)" % sig_type)
print("TLV @+0x5C: type=%d len=0x%x sig_len=%d  digest=%s" % (tlv_type, tlv_len, sig_len, digest.hex()))
print("MD5(image[0:0x%X] || 0^%d || image[0x%X:0x%X]) = %s  %s" % (sig_ptr, sig_len, sig_ptr + sig_len, image_size, m.hexdigest(), "MATCH" if m.digest() == digest else "NO MATCH"))
