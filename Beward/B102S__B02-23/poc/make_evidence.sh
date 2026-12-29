#!/usr/bin/env bash
# Regenerate the static-evidence text files under poc/evidence/ from the real firmware:
#   <1> = directory produced by poc/unpack_udx.py,  <2> = directory for the .udx files
# Usage: bash poc/make_evidence.sh <unpacked_dir> <zip_dir>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
E=$here/evidence
PY=$HOME/.conda/envs/iotverify/bin/python        # capstone lives in the iotverify conda env
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$E"
R=$1/rootfs
X=$R/myapp/ix3000
sha256sum "$X" "$R/myapp/device_service" "$R/bin/busybox" "$R/etc/init.d/rcS" "$R/usr/ix3000.tar" "$R/tmp/uImage_orig12" > "$E/sha256_vendor_files.txt"

# 1) .udx header / record tables of the vendor packages and of the forged packages
{
  for f in "$2"/*.udx; do echo "\$ od -Ax -tx4 -N 64 $(basename "$f")   # 64-byte header"; od -Ax -tx4 -N 64 "$f" | head -4; done
  echo '$ python3 poc/forge_udx.py dump <vendor .udx>'
  python3 "$here/forge_udx.py" dump "$2"/*.udx
} > "$E/udx_vendor_headers.txt" 2>&1

# 2) the whole update handler (SS_NETMAIN_UpdateFile) and the record dispatcher (PathFileEx)
python3 "$here/disasm_ix3000.py" "$X" 0x3addc 0x3b180 > "$E/ix3000_SS_NETMAIN_UpdateFile_0x3addc.asm"
python3 "$here/disasm_ix3000.py" "$X" 0x3aad0 0x3addc > "$E/ix3000_SS_NETMAIN_Update_PathFileEx_0x3aad0.asm"
python3 "$here/disasm_ix3000.py" "$X" 0x2f650 0x2f8d0 > "$E/ix3000_upgrade_cgi_0x2f650.asm"
python3 "$here/disasm_ix3000.py" "$X" 0x3a52c 0x3a640 > "$E/ix3000_SS_NETMAIN_WriteFileToFlash_0x3a52c.asm"
python3 "$here/disasm_ix3000.py" "$X" 0x5c270 0x5c3a0 > "$E/ix3000_SS_MTD_WriteLinuxKernel_0x5c270.asm"
{
  echo "\$ $PY poc/disasm_ix3000.py ix3000 0x6286c 0x62874    # model function used by the hdr[0x0c] check"
  "$PY" "$here/disasm_ix3000.py" "$X" 0x6286c 0x62874
  echo
  echo "\$ python3 poc/elf_strings.py ix3000 <VA...>          # literal-pool strings referenced below"
  python3 "$here/elf_strings.py" "$X" 0x277f81 0x277faf 0x277fdd 0x278001 0x278022 0x278046 0x271503 0x275163 \
      0x277b39 0x277dfd 0x277e04 0x277e15 0x277e10 0x277e21 0x277e36 0x277e6c 0x277e96 0x26794d 0x277de1 0x277de8
  echo
  echo "\$ python3 poc/elf_plt.py ix3000 <stub VA...>          # PLT stubs -> libc"
  python3 "$here/elf_plt.py" "$X" 0xeb98 0xf7d4 0xf990 0x17375c 0xf258 0x173328 0x17399c 0xfa80 0xee50 0xebc8 0x12dd10 0xf21c
  echo
  echo "\$ python3 poc/elf_plt.py ix3000 0xf21c ; poc/elf_strings.py ix3000 0x27799f 0x2779a6"
  python3 "$here/elf_strings.py" "$X" 0x27799f 0x2779a6 0x278893 0x27793f 0x277956 0x277971
} > "$E/ix3000_strings_plt.txt" 2>&1

# 3) import table: no verification-capable crypto function is imported
{
  echo "\$ sha256sum ix3000 ; file ix3000 ; readelf -h ix3000 | grep -E 'Class|Type|Machine|Entry' ; readelf -lW ix3000 | grep LOAD"
  sha256sum "$X"
  file "$X"
  readelf -h "$X" | grep -E 'Class|Type|Machine|Entry'
  readelf -lW "$X" | grep LOAD
  echo
  echo "\$ readelf --dyn-syms -W ix3000 | grep -c FUNC"
  readelf --dyn-syms -W "$X" | grep -c FUNC
  echo "\$ readelf --dyn-syms -W ix3000 | grep -ciE 'RSA_verify|RSA_public_decrypt|EVP_DigestVerify|EVP_Verify|DSA_verify|ECDSA_Verify'   # verify-capable imports"
  readelf --dyn-syms -W "$X" | grep -ciE 'RSA_verify|RSA_public_decrypt|EVP_DigestVerify|EVP_Verify|DSA_verify|ECDSA_Verify' || true
  echo "\$ readelf --dyn-syms -W ix3000 | awk '{print \$8}' | grep -E '^(RSA_|EVP_|SHA|MD5|HMAC|RC4|BIO_)' | sort | tr '\n' ' '   # every crypto symbol that IS imported"
  readelf --dyn-syms -W "$X" | awk '{print $8}' | grep -E '^(RSA_|EVP_|SHA|MD5|HMAC|RC4|BIO_)' | sort | tr '\n' ' '
  echo
  echo
  echo "\$ strings -a ix3000 | grep -ciE 'BEGIN (RSA |EC )?PUBLIC KEY|ssh-rsa|public_key|pubkey|signature|verify_image'   # embedded trust anchors"
  strings -a "$X" | grep -ciE 'BEGIN (RSA |EC )?PUBLIC KEY|ssh-rsa|public_key|pubkey|signature|verify_image' || true
} > "$E/ix3000_imports.txt" 2>&1

# 4) entry points: CGI table entries {handler, name} and every call site of the update functions
{
  echo "\$ python3 poc/elf_cgitable.py ix3000 0x22200 0x22480      # CGI table: {handler, name}"
  python3 "$here/elf_cgitable.py" "$X" 0x22200 0x22480
  echo
  echo "\$ $PY poc/xref_calls.py ix3000 0x3addc 0x3aad0 0x3a52c 0x3a1b0 0x3a010    # all direct call sites (bl)"
  "$PY" "$here/xref_calls.py" "$X" 0x3addc 0x3aad0 0x3a52c 0x3a1b0 0x3a010
  echo
  echo "\$ $PY poc/disasm_ix3000.py ix3000 0x2f674 0x2f69c ; 0x27c9c 0x27ca8   # Administrator check in both CGI handlers"
  "$PY" "$here/disasm_ix3000.py" "$X" 0x2f674 0x2f69c
  "$PY" "$here/disasm_ix3000.py" "$X" 0x27c9c 0x27ca8
  "$PY" "$here/disasm_ix3000.py" "$X" 0x281a4 0x281a8
} > "$E/ix3000_entry_points.txt" 2>&1
python3 "$here/disasm_ix3000.py" "$X" 0x27c7c 0x28258 > "$E/ix3000_https_cgi_0x27c7c.asm"

# 5) ONVIF daemon (device_service): its only verify-capable import and the firmware-upgrade forwarding
DS=$R/myapp/device_service
{
  echo "\$ sha256sum device_service"
  sha256sum "$DS"
  echo "\$ readelf --dyn-syms -W device_service | grep -E 'EVP_Verify|RSA_verify|RSA_public_decrypt|EVP_DigestVerify|DSA_verify|ECDSA'   # verify-capable imports"
  readelf --dyn-syms -W "$DS" | grep -E 'EVP_Verify|RSA_verify|RSA_public_decrypt|EVP_DigestVerify|DSA_verify|ECDSA' | cut -c1-90
  echo "\$ readelf -rW device_service | grep EVP_VerifyFinal"
  readelf -rW "$DS" | grep EVP_VerifyFinal
  echo "\$ $PY poc/xref_calls.py device_service 0x9778 0x2ac5d4    # call sites: EVP_VerifyFinal PLT stub, soap_evp_final"
  "$PY" "$here/xref_calls.py" "$DS" 0x9778 0x2ac5d4
  echo "\$ $PY poc/disasm_ix3000.py device_service 0x2ac6bc 0x2ac674 ; 0x2ac6c0 0x2ac6c8"
  "$PY" "$here/disasm_ix3000.py" "$DS" 0x2ac66c 0x2ac674
  "$PY" "$here/disasm_ix3000.py" "$DS" 0x2ac6c0 0x2ac6c8
  echo "\$ strings -a -t x device_service | grep -E 'soap_smd_(final|update)|cgi-bin/upgrade_cgi|-tds:StartFirmwareUpgrade$|tt:HttpFirmwareUpgrade$|tds:StartFirmwareUpgradeResponse$'"
  strings -a -t x "$DS" | grep -E 'soap_smd_(final|update)|cgi-bin/upgrade_cgi|-tds:StartFirmwareUpgrade$|tt:HttpFirmwareUpgrade$|tds:StartFirmwareUpgradeResponse$' | cut -c1-110
  echo "\$ python3 -c \"count of u32 0x12345678 (LE) and of strings containing 'udx' in device_service\""
  python3 - "$DS" <<'PYEOF'
import sys
b = open(sys.argv[1], 'rb').read()
print('u32 0x12345678:', sum(1 for i in range(len(b) - 3) if b[i:i + 4] == b'\x78\x56\x34\x12'),
      " strings containing 'udx':", len([s for s in b.split(b'\0') if b'udx' in s.lower()]))
PYEOF
} > "$E/device_service_onvif_path.txt" 2>&1

echo "evidence written to $E:"
ls -l "$E"
