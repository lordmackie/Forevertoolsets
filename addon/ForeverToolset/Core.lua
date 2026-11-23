-- Forever Toolset: core (namespace, saved variables, events, slash command)
local ADDON, ns = ...
ns.name = ADDON
ns.version = C_AddOns and C_AddOns.GetAddOnMetadata and C_AddOns.GetAddOnMetadata(ADDON, "Version") or "?"

-- Midnight-era clients can hide some values ("secret values"); treat them as unknown
local isSecret = issecretvalue or function() return false end
function ns.Safe(v) if v ~= nil and not isSecret(v) then return v end end

-- the player's class at load time, so the generated rank files only keep this class's data
do
  local ok, _, classFile = pcall(UnitClass, "player")
  if ok then ns.loadClass = ns.Safe(classFile) end
end

local PREFIX = "|cff66ccffForever Toolset|r: "
function ns.Print(...)
  local parts = {}
  for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
  DEFAULT_CHAT_FRAME:AddMessage(PREFIX .. table.concat(parts, " "))
end

-- ---------- events ----------
local frame = CreateFrame("Frame")
ns.frame = frame
local handlers = {}
function ns.On(event, fn)
  if not handlers[event] then
    handlers[event] = {}
    frame:RegisterEvent(event)
  end
  table.insert(handlers[event], fn)
end
frame:SetScript("OnEvent", function(_, event, ...)
  for _, fn in ipairs(handlers[event] or {}) do
    local ok, err = pcall(fn, event, ...)
    if not ok then ns.Print("error in " .. event .. ": " .. tostring(err)) end
  end
end)

-- ---------- "something about the character changed": one debounced refresh for all views ----------
local listeners, pending = {}, false
function ns.OnRefresh(fn) table.insert(listeners, fn) end
function ns.Refresh()
  if pending then return end
  pending = true
  C_Timer.After(0.3, function()
    pending = false
    local ok, err = pcall(ns.Character.Update)
    if not ok then ns.Print("could not read the character: " .. tostring(err)) return end
    for _, fn in ipairs(listeners) do
      local ok2, err2 = pcall(fn, ns.state)
      if not ok2 then ns.Print("error: " .. tostring(err2)) end
    end
  end)
end

ns.On("ADDON_LOADED", function(_, name)
  if name ~= ADDON then return end
  ForeverToolsetDB = ForeverToolsetDB or {}
  ForeverToolsetChar = ForeverToolsetChar or {}
  ns.db, ns.char = ForeverToolsetDB, ForeverToolsetChar
  if ns.char.panel == nil then ns.char.panel = true end
end)

ns.On("PLAYER_LOGIN", function()
  ns.Print("v" .. ns.version .. " loaded. Type /fts for commands.")
  ns.Refresh()
end)
for _, ev in ipairs({ "PLAYER_EQUIPMENT_CHANGED", "PLAYER_LEVEL_UP", "TRAIT_CONFIG_UPDATED", "PLAYER_TALENT_UPDATE",
  "ACTIVE_TALENT_GROUP_CHANGED", "ACTIVE_COMBAT_CONFIG_CHANGED" }) do
  local ok = pcall(ns.On, ev, function() ns.Refresh() end)
  if not ok then handlers[ev] = nil end   -- an event this client doesn't have
end

-- ---------- slash command ----------
ns.commands = {}
function ns.Command(name, help, fn) ns.commands[name] = { help = help, fn = fn } end

SLASH_FOREVERTOOLSET1 = "/fts"
SlashCmdList.FOREVERTOOLSET = function(msg)
  local cmd, rest = strtrim(msg or ""):match("^(%S*)%s*(.-)$")
  cmd = (cmd or ""):lower()
  local c = ns.commands[cmd]
  if c then
    local ok, err = pcall(c.fn, rest)
    if not ok then ns.Print("error: " .. tostring(err)) end
    return
  end
  if cmd ~= "help" and ns.Window then ns.Window.Toggle() return end
  ns.Print("commands:")
  local names = {}
  for k in pairs(ns.commands) do names[#names + 1] = k end
  table.sort(names)
  DEFAULT_CHAT_FRAME:AddMessage("  /fts - open the Forever Toolset window")
  for _, k in ipairs(names) do DEFAULT_CHAT_FRAME:AddMessage("  /fts " .. k .. " - " .. ns.commands[k].help) end
end
