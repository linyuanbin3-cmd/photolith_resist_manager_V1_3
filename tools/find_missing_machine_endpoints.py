import re,glob,os

tpl_files=glob.glob('templates/**/*.html', recursive=True)
pattern=re.compile(r"url_for\('\s*machine\.([a-zA-Z0-9_]+)")
refs=set()
for f in tpl_files:
    with open(f,encoding='utf-8') as fh:
        txt=fh.read()
    for m in pattern.finditer(txt):
        refs.add(m.group(1))
# find defs in modules/machine_baseline/routes.py and generic.py
defs=set()
for path in ['modules/machine_baseline/routes.py','modules/machine_baseline/generic.py']:
    if os.path.exists(path):
        with open(path,encoding='utf-8') as fh:
            for line in fh:
                m=re.match(r"def\s+([a-zA-Z0-9_]+)\s*\(", line)
                if m:
                    defs.add(m.group(1))
# also include endpoints registered via app.add_url_rule in app.py
if os.path.exists('app.py'):
    with open('app.py',encoding='utf-8') as fh:
        txt=fh.read()
    mlist=re.findall(r"endpoint=\s*['\"]([a-zA-Z0-9_]+)['\"]", txt)
    for m in mlist:
        defs.add(m)

missing=sorted([r for r in refs if r not in defs])
print('TEMPLATE machine.* refs count:', len(refs))
print('DEFINED endpoints count:', len(defs))
print('\nMissing endpoints:')
for m in missing:
    print(m)
