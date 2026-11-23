-- Forever Toolset: one line on item tooltips, e.g. "Gear Finder: #2 Head (Fury Warrior, level 42)"
local _, ns = ...

local function addLine(tooltip, id)
  local st = ns.state
  if not (st and st.spec and id) or not ns.char or ns.char.tooltip == false then return end
  local res = ns.Ranking.Rank(id, st)
  if not res.item then return end            -- not gear the Gear Finder knows: say nothing
  local spec = ns.Specs[st.spec]
  local text = ns.Ranking.Describe(res)
  local color = res.pos and (res.pos <= 3 and "|cff40ff40" or "|cffffd100") or "|cffaaaaaa"
  tooltip:AddLine(string.format("|cff66ccffGear Finder:|r %s%s|r |cff888888(%s %s, level %d)|r", color, text, spec.spec, spec.cls, st.level))
end

if TooltipDataProcessor and Enum and Enum.TooltipDataType then
  TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tooltip, data)
    if tooltip.IsForbidden and tooltip:IsForbidden() then return end
    local id = data and ns.Safe(data.id)
    local ok, err = pcall(addLine, tooltip, id)
    if not ok and not ns.tooltipErrorShown then ns.tooltipErrorShown = true ns.Print("tooltip error: " .. tostring(err)) end
  end)
end

ns.Command("tooltip", "turn the Gear Finder tooltip line on or off", function()
  ns.char.tooltip = ns.char.tooltip == false
  ns.Print("tooltip line " .. (ns.char.tooltip and "on" or "off"))
end)
