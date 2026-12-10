import hashlib, json, os, random, shutil, statistics, subprocess, time
from pathlib import Path
os.chdir(Path(__file__).parent.resolve())
cases = ['rslib-default','tsdown-default','rslib-fast','rslib-inproc','rslib-fast-inproc','tsdown-full','rslib-skip','tsdown-full-skip']
seen = {}
def run(case,trace=False):
    tool=case.split('-')[0]
    shutil.rmtree('out',ignore_errors=True)
    env={**os.environ,'NODE_OPTIONS':'--import ./compare-paths.mjs','PATH_TRACE':str(int(trace)),'PATH_CASE':case,'DTS':'1','MINIFY':'1','FORMATS':'esm,cjs,umd'}
    if trace: env['TRACE']='1'
    if case=='tsdown-full':env['TSCONFIG']='./tsconfig.strictlibs.json'
    if case.endswith('-skip'):env['TSCONFIG']='./tsconfig.skip.json'
    if 'full' in case:env['EAGER']='1'
    start=time.perf_counter()
    cmd=['node','node_modules/.bin/'+tool]+(['build'] if tool=='rslib' else [])
    p=subprocess.run(cmd,capture_output=True,text=True,env=env)
    elapsed=(time.perf_counter()-start)*1000
    if p.returncode:raise RuntimeError(p.stdout+p.stderr)
    outputs={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in Path('out').rglob('*') if f.is_file() and not f.name.endswith('.map')}
    assert outputs and outputs==seen.setdefault(tool,outputs),case
    return dict(case=case,elapsed=elapsed,events=[json.loads(l[5:]) for l in p.stderr.splitlines() if l.startswith('PATH ')],hooks=[json.loads(l[6:]) for l in p.stderr.splitlines() if l.startswith('TRACE ')])
records=[]
for i in range(8):
    order=cases.copy();random.Random(389+i).shuffle(order)
    for c in order:
        r=run(c)
        if i:records.append(r)
    print('round',i,flush=True)
for case in cases:
    vals=[r['elapsed'] for r in records if r['case']==case];print(case,round(statistics.median(vals)),[round(x) for x in vals],flush=True)
traces=[run(c,True) for _ in range(3) for c in cases[:6]]
Path('comparison.json').write_text(json.dumps({'times':records,'traces':traces}))
for r in traces[:6]:
    ev=r['events'];base=ev[0]['data'];print(r['case'],[(e['name'],e['pid'],round(e['time']-base),e.get('data') if e['name']=='program-ready' else '') for e in ev if e['name']!='file-emit'])
    emitted=[e['data'] for e in ev if e['name']=='file-emit']
    print('per-file emits',len(emitted),'unique',len(set(emitted)),flush=True)
