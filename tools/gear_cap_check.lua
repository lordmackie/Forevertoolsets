-- The Lua half of tools/gear_cap_check.py: E.gear_cap of the addon's model == the Python's, for every case.
--   lua tools/gear_cap_check.lua <cases.json>     (run from the repo root; the .py writes the cases)
package.path = "tools/golden/?.lua;" .. package.path
local J = require("json")
local ADDON = "addon/ForeverToolset/"
local ns = {}
for l in io.lines(ADDON .. "ForeverToolset.toc") do       -- the model's files in the addon's load order
  l = l:gsub("%s+$", "")
  if l == "Data\\ModelData.lua" or l:match("^Model\\[^\\]+%.lua$") then
    assert(loadfile(ADDON .. l:gsub("\\", "/")))("ForeverToolset", ns)
  end
end
local f = assert(io.open(arg[1], "r"))
local cases = J.decode(f:read("*a"))
f:close()
local bad, n = 0, 0
for _, c in ipairs(cases) do
  local got = ns.Engine.gear_cap(c.cls, c.talents, c.spec)
  local same = true
  for k, v in pairs(c.cap) do if got[k] ~= v then same = false end end
  for k in pairs(got) do if c.cap[k] == nil then same = false end end
  n = n + 1
  if not same then
    bad = bad + 1
    if bad <= 15 then
      local g = {}
      for k, v in pairs(got) do g[#g + 1] = k .. "=" .. v end
      print("  " .. c.spec .. " " .. c.level .. ": Lua {" .. table.concat(g, ",") .. "}")
    end
  end
end
print(string.format("gear_cap: %d cases (28 specs x levels 10-60), %d differ", n, bad))
os.exit(bad == 0 and 0 or 1)
