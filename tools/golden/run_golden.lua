-- Golden test of the Lua port of the Build Calculator model against the Python reference.
--   luajit tools/golden/run_golden.lua [class ...]        (run from the repo root; LuaJIT = Lua 5.1, like WoW)
-- Reads tools/golden/ref/{payloads,outputs}.jsonl (written by golden.py), runs addon/ForeverToolset/Model/*.lua on every
-- payload of a ported class, and compares: headline DPS and every candidate rotation's raw totals and breakdowns
-- (relative 1e-9), rotation names and sheet (exact), rounded details (within 0.1).
local ROOT = arg[0]:match("^(.*)/tools/golden/") or "."
package.path = ROOT .. "/tools/golden/?.lua;" .. package.path
local J = require("json")
local ADDON = ROOT .. "/addon/ForeverToolset/"

local ns = {}
for _, f in ipairs({ "Data/ModelData.lua", "Model/Py.lua", "Model/Lp.lua", "Model/Core.lua", "Model/Priest.lua", "Model/Mage.lua",
  "Model/Engine.lua" }) do
  assert(loadfile(ADDON .. f))("ForeverToolset", ns)
end
local M, E = ns.Model, ns.Engine

local only = {}
for i = 1, #arg do only[arg[i]] = true end

local function lines(path)
  local out = {}
  for l in io.lines(path) do out[#out + 1] = l end
  return out
end
local P = lines(ROOT .. "/tools/golden/ref/payloads.jsonl")
local O = lines(ROOT .. "/tools/golden/ref/outputs.jsonl")

local TOL = 1e-9
local function close(a, b)
  if type(a) ~= "number" or type(b) ~= "number" then return false end
  return math.abs(a - b) <= TOL * math.max(1, math.abs(b))
end

local fails, checked, skipped, worst = {}, 0, 0, 0
local function fail(id, what) fails[#fails + 1] = id .. ": " .. what end

local function cmp_br(id, where, got, want)
  for k, v in pairs(want) do
    if not close(got[k], v) then fail(id, where .. "[" .. k .. "] " .. tostring(got[k]) .. " vs " .. tostring(v)) return end
    local d = math.abs(got[k] - v) / math.max(1, math.abs(v))
    if d > worst then worst = d end
  end
  for k in pairs(got) do if want[k] == nil then fail(id, where .. " extra key " .. k) return end end
end

local t0 = os.clock()
for i = 1, #P do
  local p, o = J.decode(P[i]), J.decode(O[i])
  local cls = p.payload.cls
  if M.FN[cls] and (next(only) == nil or only[cls]) and p.payload.role ~= "tank" then
    local id = p.mode .. " " .. p.id
    M.MODE = p.mode
    local ok, res = pcall(E.calculate, p.payload)
    M.MODE = "elite"
    local want = J.decode(o.out)
    if not ok then fail(id, "error " .. tostring(res))
    else
      checked = checked + 1
      if res.errors then fail(id, "rotation errors: " .. table.concat(res.errors, "; ")) end
      -- debug runs: every candidate rotation, raw
      local wr, gr = want.debug.runs, res.debug.runs
      if #wr ~= #gr then fail(id, "runs " .. #gr .. " vs " .. #wr) else
        for k = 1, #wr do
          local a, b = gr[k], wr[k]
          if a.key ~= b.key then fail(id, "run key " .. a.key .. " vs " .. b.key) end
          for _, f in ipairs({ "st", "ae", "aes" }) do
            if not close(a[f], b[f]) then fail(id, b.key .. "." .. f .. " " .. tostring(a[f]) .. " vs " .. tostring(b[f])) end
            local d = math.abs(a[f] - b[f]) / math.max(1, math.abs(b[f]))
            if d > worst then worst = d end
          end
          for _, f in ipairs({ "b1", "b2", "b4" }) do cmp_br(id, b.key .. "." .. f, a[f], b[f]) end
        end
      end
      -- headline result
      local wd, gd = want.dps, res.dps
      if (wd == J.null) ~= (gd == nil) then fail(id, "dps presence") elseif gd then
        for _, f in ipairs({ "rotation", "rotation_aoe", "rotation_aoe_sus", "note_aoe", "note_aoe_sus" }) do
          if gd[f] ~= wd[f] then fail(id, f .. " '" .. tostring(gd[f]) .. "' vs '" .. tostring(wd[f]) .. "'") end
        end
        for _, f in ipairs({ "st_detail", "aoe_detail", "aoe_sus_detail" }) do
          for k, v in pairs(wd[f]) do
            if type(gd[f][k]) ~= "number" or math.abs(gd[f][k] - v) > 0.1001 then fail(id, f .. "[" .. k .. "]") end
          end
        end
      end
      -- character sheet
      for k, row in ipairs(want.sheet) do
        local g = res.sheet[k]
        if not g or g[1] ~= row[1] or not (g[2] == row[2] or close(g[2], row[2])) then
          fail(id, "sheet " .. tostring(row[1]) .. " " .. tostring(g and g[2]) .. " vs " .. tostring(row[2]))
        end
      end
    end
  else
    skipped = skipped + 1
  end
end
print(string.format("%d checked, %d skipped (classes/roles not ported), %d failures, worst relative difference %.2e, %.1f s",
  checked, skipped, #fails, worst, os.clock() - t0))
for k = 1, math.min(25, #fails) do print("  " .. fails[k]) end
os.exit(#fails == 0 and 0 or 1)
