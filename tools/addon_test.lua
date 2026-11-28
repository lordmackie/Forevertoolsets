-- Offline test of the addon's data + Ranking.lua + Export.lua, run by tools/addon_test.mjs (no game needed).
-- usage: lua tools/addon_test.lua <addon dir>   -> prints "R|spec|level|faction|mode|row|ids" lines and one "E|code" line
local dir = arg[1]
local ns = { Command = function() end, Print = print, On = function() end, OnRefresh = function() end,
  Safe = function(v) return v end, version = "test" }
-- WoW provides bit.band; plain Lua may not. Arithmetic fallback (no '&') so this file parses on Lua 5.1 and 5.3+.
bit = bit or { band = function(a, b)
  local r, p = 0, 1
  while a > 0 and b > 0 do
    if a % 2 == 1 and b % 2 == 1 then r = r + p end
    a, b, p = math.floor(a / 2), math.floor(b / 2), p * 2
  end
  return r
end }

local function load(f)
  local chunk = assert(loadfile(dir .. "/" .. f))
  chunk("ForeverToolset", ns)
end
for _, f in ipairs({ "Data/RankMeta.lua", "Data/Specs.lua", "Data/Items.lua", "Data/Talents.lua",
  "Data/Rank_Druid.lua", "Data/Rank_Hunter.lua", "Data/Rank_Mage.lua", "Data/Rank_Paladin.lua", "Data/Rank_Priest.lua",
  "Data/Rank_Rogue.lua", "Data/Rank_Shaman.lua", "Data/Rank_Warlock.lua", "Data/Rank_Warrior.lua",
  "Ranking.lua", "Export.lua" }) do load(f) end

local R = ns.Ranking
local specs = {}
for k in pairs(ns.Specs) do specs[#specs + 1] = k end
table.sort(specs)
local out = {}
for _, spec in ipairs(specs) do
  for fac = 1, 2 do
    for L = 10, 60 do
      local lists = assert(R.Lists(spec, L, fac), spec .. " " .. L)
      for _, row in ipairs(ns.RankRows) do
        out[#out + 1] = table.concat({ "R", spec, L, fac, lists.mode, row, table.concat(lists.rows[row], ",") }, "|")
      end
    end
  end
end
io.write(table.concat(out, "\n"), "\n")

-- capped stats: R.Score of every item with hit or expertise, in its own row with that row's room, for every spec that
-- has rooms, at a few levels (stored ones and ones in between); checked against rank.js's score by the Node side
out = {}
local ids = {}
for id in pairs(ns.Items) do ids[#ids + 1] = id end
table.sort(ids)
for _, spec in ipairs(specs) do
  if ns.Specs[spec].room then
    for _, L in ipairs({ 10, 20, 25, 37, 50, 60 }) do
      local W, rooms = R.Weights(spec, L), R.Room(spec, L)
      for _, id in ipairs(ids) do
        local it = R.Item(id)
        local row = R.RowForItem(it)
        if (it.stats.hit or it.stats.expertise) and rooms[row] then
          out[#out + 1] = table.concat({ "S", spec, L, row, id, string.format("%.17g", R.Score(it, W, rooms[row])) }, "|")
        end
      end
    end
  end
end
io.write(table.concat(out, "\n"), "\n")

-- one rank lookup and one export, checked by the Node side
local st = { cls = "warrior", className = "Warrior", level = 42, faction = 1, spec = "fury-warrior", role = "dps",
  gear = { Head = 10763, ["Main Hand"] = 999999, ["Finger 1"] = 2246 },
  talents = { ranks = { Cruelty = 5, ["Unbridled Wrath"] = 5, ["Not A Talent"] = 1 }, spent = 33, unspent = 0,
    trees = { Fury = 10 }, unknown = { "Not A Talent" } } }
local code, warnings = ns.Export.Code(st)
io.write("E|", code, "\n")
for _, w in ipairs(warnings) do io.write("W|", w, "\n") end
local top = R.Lists("fury-warrior", 42, 1).rows.Head[2]
local res = R.Rank(top, st)
io.write("K|", tostring(top), "|", R.Describe(res), "\n")
io.write("U|", ns.Export.Base64Url("a"), "|", ns.Export.Base64Url("ab"), "|", ns.Export.Base64Url("abc"), "|",
  ns.Export.Base64Url("\226\130\172 caf\195\169"), "\n")
