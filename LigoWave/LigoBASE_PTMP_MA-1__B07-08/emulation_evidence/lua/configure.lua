local cjson = require "cjson"
local f = assert(io.open("/usr/lib/default.json","r"))
local cfg = cjson.decode(f:read("*a"))
f:close()
local http = require "luaconf.services.http"
print("LAB http config", cjson.encode(cfg.http))
local ok,err = http.configure(cfg.http)
print("LAB http.configure",ok,err)
