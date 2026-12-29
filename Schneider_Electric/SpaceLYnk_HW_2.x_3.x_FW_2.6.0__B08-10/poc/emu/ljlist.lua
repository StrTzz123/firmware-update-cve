-- LuaJIT 2.0 bytecode lister driven by the vendor luajit itself (jit.util is built in).
-- usage: lua ljlist.lua <bytecode file>   (runs under qemu-arm -L <rootfs>)
local jutil = require("jit.util")
local path = ...
local OPS = {}
do -- LuaJIT 2.0 BCDEF order (JMP is listed twice)
  local s = "ISLT ISGE ISLE ISGT ISEQV ISNEV ISEQS ISNES ISEQN ISNEN ISEQP ISNEP ISTC ISFC IST ISF "..
            "MOV NOT UNM LEN ADDVN SUBVN MULVN DIVVN MODVN ADDNV SUBNV MULNV DIVNV MODNV ADDVV SUBVV MULVV DIVVV MODVV "..
            "POW CAT KSTR KCDATA KSHORT KNUM KPRI KNIL UGET USETV USETS USETN USETP UCLO FNEW "..
            "TNEW TDUP GGET GSET TGETV TGETS TGETB TSETV TSETS TSETB "..
            "CALLN CALLA CALLM CALL CALLMT CALLT ITERC ITERN VARG RET RET0 RET1 FORI JFORI FORL IFORL JFORL "..
            "ITERL IITERL JITERL LOOP ILOOP JLOOP JMP JMP FUNCF IFUNCF JFUNCF FUNCV IFUNCV JFUNCV FUNCC FUNCCW"
  for w in s:gmatch("%S+") do OPS[#OPS+1] = w end
end
local function fmtk(f, d)
  local k = jutil.funck(f, -1 - d)
  local t = type(k)
  if t == "string" then return string.format("%q", k) end
  if t == "proto" then return "<proto>" end
  if t == "table" then return "<table>" end
  return tostring(k)
end
local function fmtkn(f, d)
  local k = jutil.funck(f, d)
  if k == nil then return "?" end
  return tostring(k)
end
local out = {}
local function emit(s) out[#out+1] = s end
local shown = {}
local NSTR = {KSTR=1, GGET=1, GSET=1, FNEW=1, TDUP=1}
local NNUM = {KSHORT=1, KNUM=1, ADDVN=1, SUBVN=1, MULVN=1, DIVVN=1, MODVN=1}
local PRI = {[0]="nil", [1]="false", [2]="true"}
local function dump(f, name)
  local info = jutil.funcinfo(f)
  emit(string.format("-- BYTECODE %s: %s  params=%s slots=%s nbc=%s nkgc=%s nkn=%s upvalues=%s", name,
    tostring(info.loc), tostring(info.params), tostring(info.stackslots),
    tostring(info.bytecodes), tostring(info.gcconsts), tostring(info.nconsts), tostring(info.upvalues)))
  for pc = 0, info.bytecodes - 1 do
    local ins = jutil.funcbc(f, pc)
    if ins then
      local op = bit.band(ins, 0xff)
      local a = bit.band(bit.rshift(ins, 8), 0xff)
      local d = bit.band(bit.rshift(ins, 16), 0xffff) -- 2.0: B low, C high
      local b = bit.band(bit.rshift(ins, 16), 0xff)
      local c = bit.band(bit.rshift(ins, 24), 0xff)
      local nm = OPS[op + 1] or ("OP" .. op)
      local txt
      if nm == "TGETS" or nm == "TSETS" then
        txt = string.format("%-7s %3d %3d %3d", nm, a, c, b)
        if fmtk(f, b) ~= "nil" then txt = txt .. "  ; " .. fmtk(f, b) end
      elseif NSTR[nm] then
        txt = string.format("%-7s %3d %6d", nm, a, d)
        if fmtk(f, d) ~= "nil" then txt = txt .. "  ; " .. fmtk(f, d) end
      elseif NNUM[nm] then
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, fmtkn(f, d))
      elseif nm == "KPRI" then
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, PRI[d] or "?")
      elseif nm == "ISLT" or nm == "ISGE" or nm == "ISLE" or nm == "ISGT" or nm == "ISEQV" or nm == "ISNEV" or
             nm == "ADDVV" or nm == "SUBVV" or nm == "MULVV" or nm == "DIVVV" or nm == "MODVV" then
        txt = string.format("%-7s %3d %3d %3d", nm, a, b, c)
      elseif nm == "ISEQS" or nm == "ISNES" then
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, fmtk(f, d))
      elseif nm == "ISEQN" or nm == "ISNEN" then
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, fmtkn(f, d))
      elseif nm == "ISEQP" or nm == "ISNEP" then
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, PRI[d] or "?")
      elseif nm == "ISTC" or nm == "ISFC" then
        txt = string.format("%-7s %3d %3d %3d  ; %s", nm, a, d, b, PRI[b] or "?")
      elseif nm == "IST" or nm == "ISF" then
        txt = string.format("%-7s %3d %3d %3d  ; %s", nm, a, d, c, PRI[c] or "?")
      elseif nm == "CAT" then
        txt = string.format("%-7s %3d %3d %3d", nm, a, b, c)
      elseif nm == "CALLM" or nm == "CALL" or nm == "CALLMT" or nm == "CALLT" or nm == "ITERC" or nm == "ITERN" then
        txt = string.format("%-7s %3d %3d %3d", nm, a, b, c)
      elseif nm == "JMP" or nm == "FORI" or nm == "FORL" or nm == "JFORI" or nm == "JFORL" then
        txt = string.format("%-7s %3d  => %04d", nm, a, pc + 1 + ((d >= 32768 and d - 65536 or d)))
      elseif nm == "UGET" or nm == "USETV" or nm == "USETS" or nm == "USETN" or nm == "USETP" then
        local uv = jutil.funcuvname(f, d)
        txt = string.format("%-7s %3d %6d  ; %s", nm, a, d, tostring(uv))
      elseif nm == "RET" then
        txt = string.format("%-7s %3d %6d", nm, a, d)
      else
        txt = string.format("%-7s %3d %3d %3d", nm, a, b, c)
      end
      emit(string.format("%04d  %s", pc + 1, txt))
    end
  end
  for i = 1, (info.gcconsts or 0) do
    local k = jutil.funck(f, -i)
    if type(k) == "proto" and not shown[k] then
      shown[k] = true
      dump(k, string.format("%s/child%d", name, i))
    end
  end
  emit("")
end
local chunk = assert(loadfile(path))
dump(chunk, "@")
io.write(table.concat(out, "\n"))
