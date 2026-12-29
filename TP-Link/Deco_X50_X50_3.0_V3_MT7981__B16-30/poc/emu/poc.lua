-- Runs inside the emulated Deco with the firmware's own lua interpreter:
--   lua /lab/poc.lua <base64 RSA ciphertext>   (cwd = / as for uhttpd)
local mod = require "luci.model.tmp_decrypt"
local nixio = require "nixio"
local out = mod.tmp_handle_string(arg[1])
print("tmp_handle_string() returned      : " .. tostring(out))
if out then
  print("returned value, base64-decoded    : " .. nixio.bin.b64decode(out))
end
