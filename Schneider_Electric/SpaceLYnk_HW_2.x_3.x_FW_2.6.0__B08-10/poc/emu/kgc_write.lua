local j = require("jit.util")
local f = assert(loadfile(arg[1]))
for i = 2, #arg do io.write(j.funck(f, -tonumber(arg[i]))) end
