import ast, sys, os, collections
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pyport')
FILES = ['engine.py', 'model.py', 'ret60.py', 'tank60.py', 'heal.py', 'lp.py']
def is_boolish(n):
    if isinstance(n, ast.Compare): return True
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('bool', 'K', 'any', 'all'): return True
    return False
tot = collections.Counter()
per = {}
for fn in FILES:
    tree = ast.parse(open(os.path.join(D, fn)).read())
    c = collections.Counter()
    for n in ast.walk(tree):
        t = type(n).__name__
        if t in ('ListComp', 'DictComp', 'SetComp', 'GeneratorExp', 'Lambda', 'Try', 'JoinedStr', 'IfExp', 'Global', 'Starred', 'Set', 'Slice'): c[t] += 1
        if isinstance(n, ast.FunctionDef): c['FunctionDef'] += 1
        if isinstance(n, ast.Assign) and any(isinstance(tg, ast.Tuple) for tg in n.targets): c['tuple-unpack assign'] += 1
        if isinstance(n, ast.For) and isinstance(n.target, ast.Tuple): c['tuple-unpack for'] += 1
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow): c['** power'] += 1
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str): c['% str format'] += 1
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult,)) and (is_boolish(n.left) or is_boolish(n.right)): c['bool*number'] += 1
        if isinstance(n, ast.BoolOp): c['and/or expr'] += 1
        if isinstance(n, ast.Compare) and len(n.ops) > 1: c['chained compare'] += 1
        if isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops): c['in / not in'] += 1
        if isinstance(n, ast.Call):
            f = n.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else '')
            if any(k.arg is None for k in n.keywords): c['**kwargs call'] += 1
            if any(k.arg is not None for k in n.keywords): c['keyword-arg call'] += 1
            if name in ('max', 'min', 'sorted') and any(k.arg == 'key' for k in n.keywords): c[name + '(key=)'] += 1
            if name in ('sum', 'any', 'all', 'zip', 'enumerate', 'sorted', 'isinstance', 'dict', 'range'): c[name + '()'] += 1
            if name in ('get', 'setdefault', 'pop', 'update', 'items', 'values', 'split', 'replace', 'startswith', 'endswith', 'capitalize', 'lower', 'join', 'clear'): c['.' + name + '()'] += 1
            if name == 'next': c['next()'] += 1
        if isinstance(n, ast.If) or isinstance(n, ast.IfExp):
            tst = n.test
            if isinstance(tst, ast.Call) and isinstance(tst.func, ast.Name) and tst.func.id == 'T': c['if T(...) truthiness'] += 1
            elif isinstance(tst, ast.Name): c['if <name> truthiness'] += 1
    per[fn] = c; tot.update(c)
keys = sorted(tot, key=lambda k: -tot[k])
print('%-24s' % 'construct' + ''.join('%9s' % f.split('.')[0] for f in FILES) + '    total')
for k in keys:
    print('%-24s' % k + ''.join('%9d' % per[f][k] for f in FILES) + '%9d' % tot[k])
