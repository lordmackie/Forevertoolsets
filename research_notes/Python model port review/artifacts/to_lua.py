import json, math
P = json.load(open('lp_probs.json'))
def f(v):
    if v is None: return 'false'
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        if v == float('inf'): return 'math.huge'
        if v == float('-inf'): return '-math.huge'
        return repr(float(v))
    if isinstance(v, list): return '{' + ','.join(f(x) for x in v) + '}'
    if isinstance(v, dict): return '{' + ','.join(f'{k}={f(x)}' for k, x in v.items()) + '}'
with open('lp_probs.lua', 'w') as o:
    o.write('return {\n' + ',\n'.join(f(p) for p in P) + '\n}\n')
