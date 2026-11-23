-- Lua 5.1-compatible port of site/calc/py/lp.py (dense tableau simplex, Bland's rule). 1-based.
local function linprog(c, A_ub, b_ub, bounds)
  local n = #c
  local lo, hi = {}, {}
  for j = 1, n do
    local bd = bounds and bounds[j] or {0, false}
    lo[j] = bd[1] or 0.0; hi[j] = bd[2]
  end
  local A, b = {}, {}
  for i = 1, #(A_ub or {}) do
    local row = {}
    for j = 1, n do row[j] = A_ub[i][j] end
    A[i] = row; b[i] = b_ub[i]
  end
  for i = 1, #A do
    local s = 0.0
    for j = 1, n do s = s + A[i][j] * lo[j] end   -- NB: Python sum() of floats is compensated in 3.12+
    b[i] = b[i] - s
  end
  for j = 1, n do
    if hi[j] then
      local row = {}
      for k = 1, n do row[k] = 0.0 end
      row[j] = 1.0
      A[#A + 1] = row; b[#b + 1] = hi[j] - lo[j]
    end
  end
  local m = #A
  for i = 1, m do
    if b[i] < -1e-9 then
      local s = 0.0; for j = 1, n do s = s + c[j] * lo[j] end
      return {x = lo, fun = s, success = false}
    end
  end
  local W = n + m + 1
  local T = {}
  for i = 1, m do
    local r = {}
    for j = 1, n do r[j] = A[i][j] end
    for k = 1, m do r[n + k] = (k == i) and 1.0 or 0.0 end
    r[W] = math.max(0.0, b[i])
    T[i] = r
  end
  local z = {}
  for j = 1, n do z[j] = c[j] end
  for j = n + 1, W do z[j] = 0.0 end
  local basis = {}
  for i = 1, m do basis[i] = n + i end
  for _ = 1, 500 do
    local col
    for j = 1, n + m do if z[j] < -1e-12 then col = j; break end end
    if not col then break end
    local best, row
    for i = 1, m do
      local a = T[i][col]
      if a > 1e-12 then
        local r = T[i][W] / a
        if best == nil or r < best - 1e-12 or (math.abs(r - best) <= 1e-12 and basis[i] < basis[row]) then best, row = r, i end
      end
    end
    if not row then return {x = lo, fun = -math.huge, success = false} end
    local Tr = T[row]; local p = Tr[col]
    for k = 1, W do Tr[k] = Tr[k] / p end
    for i = 1, m do
      if i ~= row then
        local Ti = T[i]; local f = Ti[col]
        if f ~= 0 then for k = 1, W do Ti[k] = Ti[k] - f * Tr[k] end end
      end
    end
    local f = z[col]
    for k = 1, W do z[k] = z[k] - f * Tr[k] end
    basis[row] = col
  end
  local y = {}
  for k = 1, n + m do y[k] = 0.0 end
  for i = 1, m do y[basis[i]] = T[i][W] end
  local x, s = {}, 0.0
  for j = 1, n do x[j] = lo[j] + y[j]; s = s + c[j] * x[j] end
  return {x = x, fun = s, success = true}
end

local P = dofile(arg[1])
local maxd, maxrel, bad = 0, 0, 0
for _, p in ipairs(P) do
  local r = linprog(p.c, p.A, p.b, p.bounds)
  for j = 1, #p.x do
    local d = math.abs(r.x[j] - p.x[j]); if d > maxd then maxd = d end
    if d ~= 0 then bad = bad + 1 end
  end
  local rel = math.abs(r.fun - p.fun) / math.max(1e-300, math.abs(p.fun)); if rel > maxrel then maxrel = rel end
end
print(#P .. ' problems; max |dx| ' .. maxd .. ', entries not bit-identical ' .. bad .. ', max rel dfun ' .. maxrel)
local t0 = os.clock()
local N = 20
for _ = 1, N do for _, p in ipairs(P) do linprog(p.c, p.A, p.b, p.bounds) end end
print(string.format('lua ms per pass over all problems %.3f', (os.clock() - t0) / N * 1000))
