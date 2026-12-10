"""Alternate two implementations on the locked packages at the same paths."""
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import time

plugin = Path('node_modules/rsbuild-plugin-dts/dist/index.js')
stock = plugin.read_bytes()
start = stock.index(b'const jsExtension = extname(import.meta.filename);')
end = stock.index(b'            });\n            api.onAfterBuild', start)
assert b'childProcess.send(dtsGenOptions)' in stock[start:end]
inproc = stock[:start] + b"""dtsPromise = import('./dts.js')
                    .then(m => m.generateDts(dtsGenOptions))
                    .then(() => ({status: 'success'}));
""" + stock[end:]
formats = ('esm','cjs','umd')
ref, rows, traces = {}, [], []
rounds = int(os.getenv('ROUNDS','8'))

def run(n, mode, r):
    plugin.write_bytes(stock if mode == 'fork' else inproc)
    env = dict(os.environ, CI='true', DTS='1', DTS_COUNT=str(n), MINIFY='1', FORMATS=','.join(formats))
    for key in ('NODE_OPTIONS','NODE_COMPILE_CACHE','NODE_DISABLE_COMPILE_CACHE','RSLIB_DTS_CACHE_DIR','TRACE','PATH_CASE','PATH_TRACE'):
        env.pop(key,None)
    if r < 0:
        env.update(NODE_OPTIONS='--require='+str(Path('cache-probe.cjs').resolve()))
    shutil.rmtree('out', ignore_errors=True)
    start = time.perf_counter_ns()
    p = subprocess.run(['node','node_modules/.bin/rslib','build'],capture_output=True,text=True,env=env,timeout=120)
    ms = round((time.perf_counter_ns()-start)/1e6,3)
    if p.returncode: raise RuntimeError(p.stdout+p.stderr)
    files = {str(f.relative_to('out')): hashlib.sha256(f.read_bytes()).hexdigest()
             for f in Path('out').rglob('*') if f.is_file()}
    counts = [sum(f.startswith(fmt+'/') and f.endswith('.d.ts') for f in files) for fmt in formats]
    assert counts == [26 if i<n else 0 for i in range(3)], (counts,files.keys())
    assert files == ref.setdefault(n,files), (n,mode)
    if r<0:
        events=[json.loads(s[6:]) for s in p.stderr.splitlines() if s.startswith('CACHE ')]
        assert sum(not v['worker'] for v in events)==1 and sum(v['worker'] for v in events)==(n if mode=='fork' else 0), events
        assert all(not v['dir'] for v in events), events
        traces.append(dict(n=n,mode=mode,ts_loads=events,dts_counts=counts))
    else:
        rows.append(dict(n=n,mode=mode,round=r,ms=ms))

try:
    for r in range(-1,rounds):
        ns=[1,2,3]
        random.Random(791+r).shuffle(ns)
        for n in ns:
            for mode in (('main','fork') if (r+n)%2 else ('fork','main')):
                run(n,mode,r)
        print('finished round',r,flush=True)
finally:
    plugin.write_bytes(stock)

lines=['8-round median CLI wall time in milliseconds.' if rounds==8 else f'{rounds}-round median CLI wall time in milliseconds.',
       '', '| DTS libs | fork per lib | main | main minus fork | fork faster (pairs) |',
       '|---:|---:|---:|---:|---:|']
for n in (1,2,3):
    a,b=([row['ms'] for row in rows if row['n']==n and row['mode']==mode] for mode in ('fork','main'))
    x,y=map(statistics.median,(a,b))
    lines.append(f'| {n} | {x:.1f} | {y:.1f} | {y-x:+.1f} | {sum(f<m for f,m in zip(a,b))}/{rounds} |')
summary='\n'.join(lines)+'\n'
print(summary)
Path('multi-dts-results.json').write_text(json.dumps(dict(runs=rows,traces=traces,hashes=ref),indent=2)+'\n')
Path('multi-dts-summary.md').write_text(summary)
if os.getenv('GITHUB_STEP_SUMMARY'):
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f: f.write(summary)
