import hashlib, json, os, random, shutil, statistics, subprocess, tempfile, time
from pathlib import Path

counts = (1, 2, 4, 8)
rounds = int(os.getenv('ROUNDS', '8'))
paths = [Path('node_modules/@rslib/core/bin/rslib.js'), Path('node_modules/rsbuild-plugin-dts/dist/index.js')]
stock = {p:p.read_bytes() for p in paths}
subprocess.run(['patch','-p1','-i','rslib-1.0.3-dts-cache.patch'],check=True)
patch = {p:p.read_bytes() for p in paths}
env = dict(os.environ, CI='false', FORMATS='esm', MINIFY='1', DTS='1', TSCONFIG='./tsconfig.types.ts7.json')
for k in ('NODE_OPTIONS','NODE_COMPILE_CACHE','NODE_DISABLE_COMPILE_CACHE','RSLIB_DTS_CACHE_DIR','TRACE','NODE_V8_COVERAGE'):
    env.pop(k,None)
ref, rows, probes = {}, [], []

def run(n, v, state, tmp, probe):
    e = dict(env, DTS_COUNT=str(n),TMPDIR=str(tmp))
    trace = tmp/'trace.jsonl'
    trace.unlink(missing_ok=True)
    if probe:
        e.update(NODE_OPTIONS='--require='+str(Path('scaling-probe.cjs').resolve()),LIFETIME_LOG=str(trace))
    directory=tmp/'node-compile-cache'
    assert directory.exists()==(state=='warm')
    shutil.rmtree('out',ignore_errors=True)
    with (tmp/'build.log').open('wb') as log:
        start=time.perf_counter_ns()
        p=subprocess.run(['node','node_modules/.bin/rslib','build','--config','cache-scaling.config.mjs'],
                         env=e,stdout=log,stderr=subprocess.STDOUT,timeout=180)
        ms=(time.perf_counter_ns()-start)/1e6
    if p.returncode: raise RuntimeError((tmp/'build.log').read_text())
    assert any(f.is_file() for f in directory.rglob('*'))
    blobs={str(f.relative_to('out')):hashlib.sha256(f.read_bytes()).hexdigest() for f in Path('out').rglob('*') if f.is_file()}
    assert blobs==ref.setdefault(n,blobs)
    for i in range(8):
        names=[k for k in blobs if k.startswith(f'lib{i}/')]
        assert names and sum(k.endswith('.d.ts') for k in names)==(26 if i<n else 0)
    if probe:
        events=[json.loads(s) for s in trace.read_text().splitlines()]
        forks=[x for x in events if x['event']=='fork']
        workers=[x for x in events if x['event']=='native-dts']
        assert len(forks)==len(workers)==n
        assert {x['worker'] for x in forks}=={x['pid'] for x in workers}
        assert len({x['nativePid'] for x in workers})==n
        main_cache=forks[0]['cache']
        assert main_cache and Path(main_cache).is_relative_to(directory)
        assert all(x['cache']==main_cache for x in forks)
        assert all(x['cache']==(main_cache if v=='patch' else None) for x in workers)
        assert all(Path(x['file']).name=='tsc' and '@typescript' in Path(x['file']).parts for x in workers)
        done=[x['ms'] for x in events if x['event']=='dts-success']
        exits=[x['ms'] for x in events if x['event']=='child-exit']
        assert len(done)==len(exits)==n
        probes.append(dict(n=n,v=v,state=state,tail_ms=max(exits)-max(done),events=events))
    return round(ms,3)

try:
    for r in range(-1,rounds):
        order=list(counts);random.Random(987+r).shuffle(order)
        for n in order:
            with tempfile.TemporaryDirectory() as root:
                for v in (('patch','stock') if (r+counts.index(n))%2 else ('stock','patch')):
                    for path,data in (stock if v=='stock' else patch).items(): path.write_bytes(data)
                    tmp=Path(root)/v;tmp.mkdir()
                    for state in ('cold','warm'):
                        ms=run(n,v,state,tmp,r<0)
                        if r>=0: rows.append(dict(n=n,v=v,state=state,r=r,ms=ms))
        print('completed round',r,flush=True)
finally:
    for path,data in stock.items(): path.write_bytes(data)
lines=['Median wall time in milliseconds from process launch to exit, after preflight.','',
       '| DTS workers | Cache | Stock | Patched | Difference of medians | Median paired delta | Patch slower (pairs) |',
       '|---:|---|---:|---:|---:|---:|---:|']
for n in counts:
    for state in ('cold','warm'):
        a,b=([x['ms'] for x in rows if (x['n'],x['state'],x['v'])==(n,state,v)] for v in ('stock','patch'))
        x,y=map(statistics.median,(a,b));ds=[j-i for i,j in zip(a,b)]
        lines.append(f'| {n} | {state} | {x:.1f} | {y:.1f} | {y-x:+.1f} | {statistics.median(ds):+.1f} | {sum(i>0 for i in ds)}/{rounds} |')
summary='\n'.join(lines)+'\n';print(summary)
Path('scaling-results.json').write_text(json.dumps(dict(runs=rows,probes=probes,hashes=ref),indent=2)+'\n')
Path('scaling-summary.md').write_text(summary)
if 'GITHUB_STEP_SUMMARY' in os.environ:
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write(summary)
