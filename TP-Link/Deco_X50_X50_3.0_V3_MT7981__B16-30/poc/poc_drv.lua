-- Driver for the firmware's own decryption routine (run with the vendor lua):
--   lua poc_drv.lua <base64 RSA ciphertext as sent in cloud_account.password>
-- It only calls luci.model.tmp_decrypt.tmp_handle_string(), the function the
-- mobile_app / cloud controllers use for cloud_account.username and
-- cloud_account.password (see README), and base64-decodes its return value.
local ok, mod = pcall(require, "luci.model.tmp_decrypt")
if not ok then
  print("require failed: " .. tostring(mod))
  os.exit(1)
end
local nixio = require "nixio"
local out = mod.tmp_handle_string(arg[1])
print("tmp_handle_string() returned : " .. tostring(out))
if out then
  print("returned value, base64-decoded: " .. nixio.bin.b64decode(out))
end
