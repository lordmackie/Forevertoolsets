-- Forever Toolset: Gear Finder rankings (generated from the site by tools/gen_addon_data.mjs)
local _, ns = ...
local R = {}
ns.Ranking = R

local CLASS_BIT = { Warrior = 1, Paladin = 2, Hunter = 4, Rogue = 8, Priest = 16, Shaman = 32, Mage = 64, Warlock = 128, Druid = 256 }
local MODES = { n = "normal", d = "dual", t = "twohand" }

local function split(s, sep)
  local out, i = {}, 1
  while true do
    local j = s:find(sep, i, true)
    if not j then out[#out + 1] = s:sub(i) return out end
    out[#out + 1] = s:sub(i, j - 1)
    i = j + #sep
  end
end
-- "k=v,k=v" -> {k = v}, and the keys in their packed order (data.json's), so a score adds them up in rank.js's order
local function stats(packed)
  local t, order = {}, {}
  if packed == "" then return t, order end
  for _, kv in ipairs(split(packed, ",")) do
    local k, v = kv:match("^(.-)=(.*)$")
    t[k] = tonumber(v)
    order[#order + 1] = k
  end
  return t, order
end

-- ---------- items ----------
local itemCache = {}
function R.Item(id)
  if not id then return end
  local it = itemCache[id]
  if it then return it end
  local packed = ns.Items[id]
  if not packed then return end
  local f = split(packed, "\t")
  local st, order = stats(f[10] or "")
  it = { id = id, name = f[1], slot = f[2], type = f[3], req = tonumber(f[4]), q = tonumber(f[5]), fac = tonumber(f[6]),
    mask = tonumber(f[7]), flags = tonumber(f[8]), src = f[9], stats = st, order = order, speed = tonumber(f[11]) or 0 }
  itemCache[id] = it
  return it
end

function R.ItemName(id, plain)
  local it = R.Item(id)
  local name = it and it.name or (C_Item and C_Item.GetItemNameByID and C_Item.GetItemNameByID(id)) or ("item " .. tostring(id))
  if plain or not it then return name end
  local c = ITEM_QUALITY_COLORS and ITEM_QUALITY_COLORS[it.q]
  return c and c.hex and (c.hex .. name .. "|r") or name
end

-- ---------- weights and scores ----------
local weightCache = {}
local function clampLevel(L) return math.max(10, math.min(60, L or 10)) end
function R.Weights(spec, level)
  level = clampLevel(level)
  local k = spec .. "|" .. level
  if not weightCache[k] then weightCache[k] = stats(ns.Specs[spec].w[level]) end
  return weightCache[k]
end
-- each row's room per capped stat (hit, expertise) for the Gear Finder's published set: {Head = {hit = 2.5}, ...}
local roomCache = {}
function R.Room(spec, level)
  level = clampLevel(level)
  local k = spec .. "|" .. level
  if not roomCache[k] then
    local out, packed = {}, ns.Specs[spec].room and ns.Specs[spec].room[level]
    for _, part in ipairs(packed and packed ~= "" and split(packed, ";") or {}) do
      local row, st = part:match("^(.-):(.*)$")
      out[row] = stats(st)
    end
    roomCache[k] = out
  end
  return roomCache[k]
end
-- rank.js's score: an item's stats times the weights, in its stats' order; room (the row's, or nil): a capped stat
-- counts at its below-cap weight up to the room and at its above-cap weight (k_over) for the rest
function R.Score(item, W, room)
  local s = 0
  for _, k in ipairs(item.order or {}) do
    local v = item.stats[k]
    if room and room[k] ~= nil then
      local b = math.max(0, math.min(v, room[k]))
      s = s + (b * (W[k] or 0) + (v - b) * (W[k .. "_over"] or 0))
    elseif W[k] and W[k] ~= 0 then s = s + v * W[k] end
  end
  return s
end

-- ---------- ranked lists: { mode, notes = {text}, rows = { Head = {id, ...}, ... } } ----------
local listCache = {}
function R.Lists(spec, level, faction)
  level = clampLevel(level)
  local k = spec .. "|" .. level .. "|" .. faction
  if listCache[k] then return listCache[k] end
  local byFac = ns.Ranks and ns.Ranks[spec]
  local ranges = byFac and byFac[faction]
  if not ranges then return end
  for _, r in ipairs(ranges) do
    local from, to = r:match("^(%d+)%-(%d+)|")
    if level >= tonumber(from) and level <= tonumber(to) then
      local f = split(r, "|")
      local out = { mode = MODES[f[2]], notes = {}, rows = {} }
      for _, i in ipairs(f[3] ~= "" and split(f[3], ",") or {}) do out.notes[#out.notes + 1] = ns.RankNotes[tonumber(i)] end
      for i = 4, #f do
        local row, ids = f[i]:match("^(.-):(.*)$")
        local list = {}
        for _, id in ipairs(ids ~= "" and split(ids, ",") or {}) do list[#list + 1] = tonumber(id) end
        out.rows[row] = list
      end
      listCache[k] = out
      return out
    end
  end
end

-- which Gear Finder row an equipped slot is compared against
function R.RowForSlot(slot, mode)
  if slot == "Finger 1" or slot == "Finger 2" then return "Rings" end
  if slot == "Trinket 1" or slot == "Trinket 2" then return "Trinkets" end
  if slot == "Main Hand" then return "Weapon" end
  if slot == "Off Hand" then return mode == "dual" and "Weapon" or "Off Hand" end
  return slot
end

-- the row an item would be compared in, from its equip slot
local SLOT_ROW = { Finger = "Rings", Trinket = "Trinkets", ["One-Hand"] = "Weapon", ["Main Hand"] = "Weapon", ["Two-Hand"] = "Weapon",
  ["Off Hand (Weapon)"] = "Off Hand", ["Off Hand (Shield)"] = "Off Hand", ["Held In Off-hand"] = "Off Hand",
  Ranged = "Ranged", Thrown = "Ranged", Relic = "Ranged" }
function R.RowForItem(item) return SLOT_ROW[item.slot] or item.slot end

-- rank of one item for the character: { row, pos (1..N or nil), score, top1, pct, usable, why }
function R.Rank(id, st)
  local item = R.Item(id)
  if not item then return { why = "not in the Gear Finder data" } end
  local lists = R.Lists(st.spec, st.level, st.faction)
  if not lists then return { why = "no rankings for this spec" } end
  local W = R.Weights(st.spec, st.level)
  local res = { item = item }
  -- found in any row's top list? (one-handers can appear under Weapon and Off Hand)
  for _, row in ipairs(ns.RankRows) do
    for pos, x in ipairs(lists.rows[row] or {}) do
      if x == id then res.row, res.pos = row, pos break end
    end
    if res.pos then break end
  end
  res.row = res.row or R.RowForItem(item)
  -- scored as the site scores that row: capped stats against the published set's room, not the gear the player wears
  local room = R.Room(st.spec, st.level)[res.row]
  res.score = R.Score(item, W, room)
  local top = lists.rows[res.row] and lists.rows[res.row][1]
  local topItem = top and R.Item(top)
  res.top1 = top
  if topItem then
    local ts = R.Score(topItem, W, room)
    if ts > 0 then res.pct = res.score / ts end
  end
  if item.mask and item.mask ~= 0 and bit.band(item.mask, CLASS_BIT[st.className] or 0) == 0 then res.why = "not for your class"
  elseif item.req and item.req > st.level then res.why = "requires level " .. item.req
  elseif item.fac ~= 0 and item.fac ~= st.faction then res.why = "other faction" end
  return res
end

function R.Describe(res)
  if res.pos then return string.format("#%d %s", res.pos, res.row) end
  if res.why and not res.item then return res.why end
  local s = "below top " .. ns.RankTopN .. " " .. (res.row or "")
  if res.pct then s = s .. string.format(" (%d%% of #1)", math.floor(res.pct * 100 + 0.5)) end
  if res.why then s = s .. ", " .. res.why end
  return s
end
