local jutil = require("jit.util")
local f = assert(loadfile(arg[1]))
local idx = tonumber(arg[2])
if idx then
  local k = f
  for d in tostring(idx):gmatch("%d+") do k = jutil.funck(k, -1 - tonumber(d)) end
  f = k
end
local info = jutil.funcinfo(f)
for i = 1, info.gcconsts do
  local k = jutil.funck(f, -i)
  local t = type(k)
  if t == "string" then print(string.format("D=%2d %q", i - 1, k)) else print(string.format("D=%2d <%s>", i - 1, t)) end
end
for i = 0, info.nconsts - 1 do print(string.format("kn[%d]=%s", i, tostring(jutil.funck(f, i)))) end
