-- Forever Toolset model: small helpers that reproduce Python behaviour the calculator model relies on,
-- so the Lua port (Model/*.lua) can mirror site/calc/py line by line and give the same numbers.
local _, ns = ...
local Py = {}
ns.Py = Py

-- Python truthiness for the values the model uses: None/False/0/"" are false (in Lua 0 and "" are true)
function Py.truthy(v) return v ~= nil and v ~= false and v ~= 0 and v ~= "" end
-- bool -> 1/0, as when Python multiplies by a comparison or bool(...)
function Py.b(v) if Py.truthy(v) then return 1 end return 0 end
-- Python's "a if c else b" (both sides already evaluated)
function Py.iff(c, a, b) if c then return a end return b end

-- sum() of floats as CPython 3.12+ does it (Neumaier compensated summation)
function Py.sum(list)
  local f, c = 0.0, 0.0
  for i = 1, #list do
    local x = list[i]
    local t = f + x
    if math.abs(f) >= math.abs(x) then c = c + ((f - t) + x) else c = c + ((x - t) + f) end
    f = t
  end
  if c ~= 0 and c == c and c ~= math.huge and c ~= -math.huge then f = f + c end
  return f
end

-- ordered dict: Python dicts keep insertion order, and the model's breakdowns, ties and sorts depend on it.
-- Keys are kept in t.__k; set/get/pop/items keep that order like a Python dict does.
function Py.od(src)
  local t = { __k = {} }
  if src then for _, k in ipairs(src.__k) do Py.set(t, k, src[k]) end end
  return t
end
function Py.set(t, k, v)
  if t[k] == nil then t.__k[#t.__k + 1] = k end
  t[k] = v
end
function Py.pop(t, k)
  local v = t[k]
  if v ~= nil then
    t[k] = nil
    for i, x in ipairs(t.__k) do if x == k then table.remove(t.__k, i) break end end
  end
  return v
end
function Py.items(t)
  local i, keys = 0, t.__k
  return function()
    i = i + 1
    local k = keys[i]
    if k ~= nil then return k, t[k] end
  end
end
function Py.len(t) return #t.__k end

function Py.get(t, k, d)
  local v = t[k]
  if v == nil then return d end
  return v
end

-- shallow copy with overrides (Python dict(e, k=v))
function Py.copy(t, over)
  local o = {}
  for k, v in pairs(t) do o[k] = v end
  if over then for k, v in pairs(over) do o[k] = v end end
  return o
end

-- max(list, key=...) keeps the FIRST maximum, like Python; key returns a number
function Py.maxby(list, key)
  local best, bv
  for _, x in ipairs(list) do
    local v = key(x)
    if best == nil or v > bv then best, bv = x, v end
  end
  return best
end

-- stable sort (Python's sort is stable; table.sort is not)
function Py.sorted(list, less)
  local out = {}
  for i, x in ipairs(list) do out[i] = { x, i } end
  table.sort(out, function(a, b)
    if less(a[1], b[1]) then return true end
    if less(b[1], a[1]) then return false end
    return a[2] < b[2]
  end)
  for i, p in ipairs(out) do out[i] = p[1] end
  return out
end

function Py.concat(a, b)
  local o = {}
  for _, x in ipairs(a) do o[#o + 1] = x end
  for _, x in ipairs(b) do o[#o + 1] = x end
  return o
end

-- plain-text helpers (Lua patterns treat "(" and "." as special)
function Py.contains(s, sub) return s:find(sub, 1, true) ~= nil end
function Py.startswith(s, p) return s:sub(1, #p) == p end
function Py.replace(s, old, new)
  local out, i = {}, 1
  while true do
    local j = s:find(old, i, true)
    if not j then out[#out + 1] = s:sub(i) break end
    out[#out + 1] = s:sub(i, j - 1)
    out[#out + 1] = new
    i = j + #old
  end
  return table.concat(out)
end
function Py.split0(s, sep)   -- s.split(sep)[0]
  local j = s:find(sep, 1, true)
  if j then return s:sub(1, j - 1) end
  return s
end
function Py.capitalize(s) return s:sub(1, 1):upper() .. s:sub(2):lower() end

-- f"{x:.1f}": Python rounds the exact binary value of x to one decimal, ties to even. Microsoft's old C runtime
-- (Lua 5.1 and WoW on Windows) doesn't: it rounds 1.45 (really 1.44999999999999995559) up to 1.5, and exact ties
-- (2.25) away from zero. So the digit is decided here with exact arithmetic and printf only ever sees integers.
-- 10|x| = 8|x| + 2|x|; both terms are exact (power-of-two scaling) and Knuth's two-sum gives s + e = 10|x| exactly.
-- Then 10|x| is compared with the midpoint floor(s) + 0.5: (s - floor(s)) - 0.5 is exact (both are multiples of
-- ulp(s) and the result is smaller than 0.5), and the sign of that plus e is the sign of the exact difference.
function Py.f1(x)
  local a = math.abs(x)
  if a ~= a or a >= 2 ^ 49 then return string.format("%.1f", x) end   -- nan, inf, huge: never seen on the sheet
  local u, v = 8 * a, 2 * a
  local s = u + v
  local bv = s - u
  local e = (u - (s - bv)) + (v - bv)
  local f = math.floor(s)
  local d = ((s - f) - 0.5) + e
  local r = f
  if d > 0 or (d == 0 and f % 2 == 1) then r = f + 1 end              -- above the midpoint, or a tie with odd f
  local digit = r % 10
  local sign = (x < 0 or (x == 0 and 1 / x < 0)) and "-" or ""           -- Python keeps the sign: -0.04 -> -0.0
  return sign .. string.format("%.0f", (r - digit) / 10) .. "." .. string.format("%.0f", digit)
end

-- round(x, 1): Python rounds the exact binary value; the result is the double nearest that one-decimal number
function Py.round1(x) return tonumber(Py.f1(x)) end
