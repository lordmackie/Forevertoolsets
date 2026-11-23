-- Forever Toolset: "FTS1." build code for the website's Build Calculator (Build code panel)
-- Format (site/calc/index.html buildCode/loadcode): "FTS1." .. base64url(JSON {c, r, t, g}); extra keys are ignored by the site.
local _, ns = ...
local E = {}
ns.Export = E

-- ---------- minimal JSON writer: sorted keys, so the same character gives the same code ----------
local function isArray(t)
  local n = 0
  for _ in pairs(t) do n = n + 1 end
  for i = 1, n do if t[i] == nil then return false end end
  return n > 0
end
local ESC = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }
local function encode(v)
  local t = type(v)
  if t == "string" then
    return '"' .. v:gsub('[%c"\\]', function(c) return ESC[c] or string.format("\\u%04x", c:byte()) end) .. '"'
  elseif t == "number" then
    if v ~= v or v == math.huge or v == -math.huge then return "null" end
    if v == math.floor(v) and math.abs(v) < 1e15 then return string.format("%d", v) end
    return string.format("%.14g", v)
  elseif t == "boolean" then
    return tostring(v)
  elseif t == "table" then
    if isArray(v) then
      local parts = {}
      for i = 1, #v do parts[i] = encode(v[i]) end
      return "[" .. table.concat(parts, ",") .. "]"
    end
    local keys = {}
    for k in pairs(v) do keys[#keys + 1] = tostring(k) end
    table.sort(keys)
    local parts = {}
    for _, k in ipairs(keys) do
      local x = v[k]
      if x == nil then x = v[tonumber(k)] end
      parts[#parts + 1] = encode(k) .. ":" .. encode(x)
    end
    return "{" .. table.concat(parts, ",") .. "}"
  end
  return "null"
end
E.JSON = encode

-- ---------- base64url without padding (same as the site's b64e) ----------
local B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
function E.Base64Url(s)
  local out = {}
  for i = 1, #s, 3 do
    local a, b, c = s:byte(i, i + 2)
    local n = a * 65536 + (b or 0) * 256 + (c or 0)
    local q = {}
    for j = 3, 0, -1 do
      local k = math.floor(n / 64 ^ j) % 64
      q[#q + 1] = B64:sub(k + 1, k + 1)
    end
    local keep = c and 4 or (b and 3 or 2)
    out[#out + 1] = table.concat(q, "", 1, keep)
  end
  return table.concat(out)
end

-- ---------- the build code ----------
function E.Code(st)
  local warnings = {}
  if not st.talents then warnings[#warnings + 1] = "talents could not be read (" .. tostring(st.talentError) .. ")" end
  local t = st.talents and st.talents.ranks or {}
  if st.talents and #st.talents.unknown > 0 then
    warnings[#warnings + 1] = "talents the website doesn't know (left out): " .. table.concat(st.talents.unknown, ", ")
  end
  local known = {}
  for _, tree in ipairs(ns.Talents[st.cls] or {}) do for _, x in ipairs(tree.talents) do known[x.n] = true end end
  local tal = {}
  for name, rank in pairs(t) do if known[name] then tal[name] = rank end end
  local g, missing = {}, {}
  for slot, id in pairs(st.gear) do
    g[slot] = id
    if not ns.Items[id] then missing[#missing + 1] = slot end
  end
  table.sort(missing)
  if #missing > 0 then warnings[#warnings + 1] = "items the website doesn't have (it will skip them): " .. table.concat(missing, ", ") end
  local spent = st.talents and st.talents.spent or 0
  if 9 + spent ~= st.level and spent < 51 then
    warnings[#warnings + 1] = string.format("the calculator sets level from talent points: %d points = level %d (you are %d)",
      spent, math.min(60, 9 + spent), st.level)
  end
  local x = { v = ns.version, lvl = st.level, spec = st.spec, unspent = st.talents and st.talents.unspent or nil }
  -- the addon's own result, so the website's numbers for this code can be checked against it
  local res = ns.Calc and ns.Calc.Run(st)
  if res and res.dps then x.res = { st = res.dps.st, aoe = res.dps.aoe, aoe_sus = res.dps.aoe_sus } end
  local payload = { c = st.cls, r = st.role, t = tal, g = g, x = x }
  return "FTS1." .. E.Base64Url(encode(payload)), warnings
end

ns.Command("export", "print the Build Calculator code (also in the /fts window)", function()
  local st = ns.state or ns.Character.Update()
  local code, warnings = E.Code(st)
  for _, w in ipairs(warnings) do ns.Print("note: " .. w) end
  if ns.Window then ns.Window.Show("export") else ns.Print(code) end
end)
