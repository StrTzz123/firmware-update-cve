#!/usr/bin/env bash
# Read-only verification of the B13-02 finding against an extracted rootfs (poc/extract.py output).
# usage: verify_static.sh <rootfs>      (strings/readelf from ~/.conda/envs/iotverify/bin)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
U=${1:?rootfs}
echo "## 1. does anything reference ipmi_lan.conf or its parser keywords?"
grep -rla 'ipmi_lan\.conf' "$U" | sed "s|$U|<rootfs>|"; echo "(no lines above = no reference)"
for f in "$U"/lib/*.so* "$U"/bin/* "$U"/sbin/*; do
  [ -f "$f" ] && [ ! -L "$f" ] && strings -a -n 5 "$f" | grep -E 'allowed_auths|^priv_limit$|^chan_id$' | sed "s|^|$(basename "$f"): |"
done; echo "(no lines above = no binary parses ipmi_lan.conf)"
echo "## 2. the shipped file"
cat -n "$U/etc/ipmi_lan.conf"
echo "## 3. where the IPMI LAN server gets its users"
readelf -sW "$U/lib/libpp_bmc_core.so.1.0" | awk '$7=="UND" && $8 ~ /^pp_um_/{print $8}' | sed 's/@.*//' | sort -u
readelf -sW "$U/lib/libpp_bmc_lanserv.so.1.0" | awk '$7=="UND" && $8 ~ /^pp_(cfg|bmc_core_handle)/{print $8}' | sed 's/@.*//' | sort -u
echo "## 4. IPMI user / channel configuration keys"
strings -a -n 6 "$U/lib/libpp_bmc_core.so.1.0" | grep -E 'ipmi_uid|ipmi\.channel|channel_access\[.*auth'
strings -a -n 4 "$U/lib/libpp_bmc_lanserv.so.1.0" | grep -E '^bmc\.lan\.port$|^rmcp\.c$|^lan_.*\.c$'
