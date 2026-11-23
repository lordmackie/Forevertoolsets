-- Forever Toolset: API probe (development). "/fts probe", then /reload, writes ForeverToolsetDB.probe
-- to WTF/Account/<account>/SavedVariables/ForeverToolset.lua so the results can be read on disk.
local _, ns = ...

local isSecret = issecretvalue or function() return false end

-- copy a value into plain saved-variable data (no functions, userdata, secret values or cycles)
local function plain(v, depth)
  depth = depth or 0
  if isSecret(v) then return "<secret>" end
  local t = type(v)
  if t == "string" or t == "number" or t == "boolean" or t == "nil" then return v end
  if t ~= "table" then return "<" .. t .. ">" end
  if depth > 6 then return "<deep>" end
  local out = {}
  for k, x in pairs(v) do
    if not isSecret(k) and (type(k) == "string" or type(k) == "number") then out[k] = plain(x, depth + 1) end
  end
  return out
end

-- call fn(...) safely; return {ok=true, r={results}} or {ok=false, err=...}
local function try(fn, ...)
  if type(fn) ~= "function" then return { ok = false, err = "missing" } end
  local res = { pcall(fn, ...) }
  if not res[1] then return { ok = false, err = tostring(res[2]) } end
  local r = {}
  for i = 2, #res do r[i - 1] = plain(res[i]) end
  return { ok = true, r = r }
end
local function first(fn, ...)
  local res = { pcall(fn, ...) }
  if res[1] then return res[2] end
end

local function probeGlobals()
  local names = {
    "GetTalentInfo", "GetNumTalentTabs", "GetTalentTabInfo", "GetNumTalents", "GetUnspentTalentPoints", "UnitCharacterPoints",
    "GetItemInfo", "GetItemStats", "GetItemInfoInstant", "GetInventorySlotInfo", "GetInventoryItemID", "GetInventoryItemLink",
    "issecretvalue", "GetBuildInfo", "UnitLevel", "UnitClass",
  }
  local out = {}
  for _, n in ipairs(names) do out[n] = type(_G[n]) end
  local ns_ = { "C_Traits", "C_ClassTalents", "C_SpecializationInfo", "C_Item", "C_Spell", "C_EncodingUtil", "C_TooltipInfo",
    "TooltipDataProcessor", "C_PaperDollInfo", "C_GameRules", "C_RestrictedActions", "C_AddOns", "C_Timer", "TooltipUtil" }
  for _, n in ipairs(ns_) do
    local t = _G[n]
    local fns = {}
    if type(t) == "table" then for k, v in pairs(t) do if type(v) == "function" then fns[#fns + 1] = k end end end
    table.sort(fns)
    out[n] = type(t) == "table" and fns or type(t)
  end
  out.WOW_PROJECT_ID = WOW_PROJECT_ID
  out.frames = {
    CharacterFrame = CharacterFrame and true or false,
    PaperDollFrame = PaperDollFrame and true or false,
    GameTooltip_ProcessInfo = (GameTooltip and GameTooltip.ProcessInfo) and true or false,
    Enum_TooltipDataType_Item = Enum and Enum.TooltipDataType and Enum.TooltipDataType.Item,
  }
  return out
end

local function probeCharacter()
  return {
    build = try(GetBuildInfo),
    class = try(UnitClass, "player"),
    level = try(UnitLevel, "player"),
    race = try(UnitRace, "player"),
    faction = try(UnitFactionGroup, "player"),
    name = try(UnitName, "player"),
  }
end

local function probeGear()
  local out = {}
  for slot = 0, 19 do
    local id = first(GetInventoryItemID, "player", slot)
    local rec = { id = plain(id), link = plain(first(GetInventoryItemLink, "player", slot)) }
    if id and not isSecret(id) then
      if C_Item and C_Item.GetItemInfo then rec.info = try(C_Item.GetItemInfo, id) end
      local link = first(GetInventoryItemLink, "player", slot)
      if link and C_Item and C_Item.GetItemStats then rec.stats = try(C_Item.GetItemStats, link) end
      if not rec.stats and GetItemStats and link then rec.stats_global = try(GetItemStats, link) end
      if C_Item and C_Item.GetItemInfoInstant then rec.instant = try(C_Item.GetItemInfoInstant, id) end
    end
    out[slot] = rec
  end
  if C_PaperDollInfo and C_PaperDollInfo.GetInventorySlotInfo then
    out.slotNames = {}
    for _, n in ipairs({ "HEADSLOT", "NECKSLOT", "SHOULDERSLOT", "BACKSLOT", "CHESTSLOT", "WRISTSLOT", "HANDSSLOT", "WAISTSLOT",
      "LEGSSLOT", "FEETSLOT", "FINGER0SLOT", "FINGER1SLOT", "TRINKET0SLOT", "TRINKET1SLOT", "MAINHANDSLOT", "SECONDARYHANDSLOT",
      "RANGEDSLOT", "AMMOSLOT" }) do
      out.slotNames[n] = try(C_PaperDollInfo.GetInventorySlotInfo, n)
    end
  end
  return out
end

local function probeTalents()
  local T, CT, SI = C_Traits, C_ClassTalents, C_SpecializationInfo
  local out = {}
  if not (T and CT) then out.err = "no C_Traits/C_ClassTalents"; return out end
  out.activeConfigID = try(CT.GetActiveConfigID)
  if SI then
    out.activeSpecGroup = try(SI.GetActiveSpecGroup)
    out.numSpecGroups = try(SI.GetNumSpecGroups)
    out.combatConfig1 = try(SI.GetCombatConfigIDForSpecGroup, 1)
    out.combatConfig2 = try(SI.GetCombatConfigIDForSpecGroup, 2)
    out.specialization = try(SI.GetSpecialization)
  end
  local configID = first(CT.GetActiveConfigID)
  if not configID and SI then
    local g = first(SI.GetActiveSpecGroup)
    configID = g and first(SI.GetCombatConfigIDForSpecGroup, g)
  end
  out.configID = plain(configID)
  if not configID then return out end
  local info = first(T.GetConfigInfo, configID)
  out.configInfo = plain(info)
  local treeID = info and info.treeIDs and info.treeIDs[1]
  out.treeID = plain(treeID)
  if not treeID then return out end
  out.groups = try(T.GetGroupDisplayInfoByTreeID, treeID)
  local gids = {}
  local groups = first(T.GetGroupDisplayInfoByTreeID, treeID) or {}
  for _, g in ipairs(groups) do gids[#gids + 1] = g.groupID end
  out.groupCurrency = try(T.GetGroupCurrencyInfo, configID, gids)
  out.treeCurrency = try(T.GetTreeCurrencyInfo, configID, treeID, false)
  local nodes = {}
  for _, nodeID in ipairs(first(T.GetTreeNodes, treeID) or {}) do
    local n = first(T.GetNodeInfo, configID, nodeID)
    if n then
      local rec = {
        id = nodeID, x = plain(n.posX), y = plain(n.posY), vis = plain(n.isVisible), rank = plain(n.ranksPurchased),
        active = plain(n.activeRank), cur = plain(n.currentRank), max = plain(n.maxRanks), groups = plain(n.groupIDs),
        entries = plain(n.entryIDs), activeEntry = plain(n.activeEntry), type = plain(n.type), edges = #(n.visibleEdges or {}),
      }
      local entryID = (n.activeEntry and n.activeEntry.entryID) or (n.entryIDs and n.entryIDs[1])
      local e = entryID and first(T.GetEntryInfo, configID, entryID)
      local d = e and e.definitionID and first(T.GetDefinitionInfo, e.definitionID)
      if d then
        rec.spellID = plain(d.spellID)
        rec.overrideName = plain(d.overrideName)
        if d.spellID and C_Spell and C_Spell.GetSpellName then rec.name = plain(first(C_Spell.GetSpellName, d.spellID)) end
      end
      nodes[#nodes + 1] = rec
    end
  end
  out.nodes = nodes
  return out
end

-- tooltip: record the first few item tooltips seen after a probe
local tipSeen = 0
local function hookTooltipProbe()
  if not (TooltipDataProcessor and Enum and Enum.TooltipDataType) then return "no TooltipDataProcessor" end
  TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tooltip, data)
    if tipSeen >= 5 or not ns.db or not ns.db.probe then return end
    tipSeen = tipSeen + 1
    local name = tooltip and tooltip.GetName and tooltip:GetName()
    ns.db.probe.tooltips = ns.db.probe.tooltips or {}
    table.insert(ns.db.probe.tooltips, { tooltip = plain(name), id = plain(data and data.id), link = plain(data and data.hyperlink) })
  end)
  return "hooked"
end

ns.Command("probe", "record client API results for development (then /reload)", function()
  local p = { time = time and time() or 0 }
  p.globals = probeGlobals()
  p.character = probeCharacter()
  p.gear = probeGear()
  p.talents = probeTalents()
  p.tooltipHook = hookTooltipProbe()
  ns.db.probe = p
  local n = p.talents.nodes and #p.talents.nodes or 0
  ns.Print("probe recorded (" .. n .. " talent nodes). Hover a few items, then type /reload to save it.")
end)
