import hashlib, json, os, platform, shutil, statistics, subprocess, time
from pathlib import Path

# All six configurations run on the same runner in a balanced crossover.
cases = [f'{tool}/{mode}' for tool in ('rslib','tsdown') for mode in ('checked','noCheck','js')]
plugin = Path('node_modules/rolldown-plugin-dts/dist/index.mjs')
stock = plugin.read_bytes()
line = b'\n\t\t"--noCheck",\n'
assert stock.count(line) == 1
checked = stock.replace(line,b'\n')
project = Path('tsconfig.aligned.json')
result = {'versions': {}, 'probes': {}, 'dts': {}, 'samples': [], 'summary': {}}
for pkg in ['@rslib/core','tsdown','rolldown-plugin-dts','typescript']:
    result['versions'][pkg] = json.loads((Path('node_modules')/pkg/'package.json').read_text())['version']
result['versions'].update(node=subprocess.check_output(['node','-v'],text=True).strip(), platform=platform.platform())
print(result['versions'], flush=True)
def build(case):
    tool,mode = case.split('/')
    target = checked if (tool, mode) == ('tsdown','checked') else stock
    if plugin.read_bytes() != target: plugin.write_bytes(target)
    project.write_text(json.dumps({'extends':'./tsconfig.types.ts7.json','compilerOptions':{'noCheck':mode=='noCheck'}}))
    env = dict(os.environ, CI='true', DTS='0' if mode=='js' else '1', DTS_COUNT='2',
               TSCONFIG='./'+project.name, FORMATS='esm,cjs,umd', MINIFY='1',NODE_DISABLE_COMPILE_CACHE='1')
    shutil.rmtree('out',ignore_errors=True)
    args = ['node', 'node_modules/@rslib/core/bin/rslib.js','build'] if tool=='rslib' else ['node','node_modules/tsdown/dist/run.mjs']
    t = time.perf_counter_ns()
    proc = subprocess.run(args,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    return (time.perf_counter_ns()-t)/1e6,proc.returncode,proc.stdout.decode(errors='replace')
entry = Path('src/index.ts')
original_source = entry.read_bytes()
try:
    entry.write_bytes(original_source + b'\nexport function dtsDiagnosticProbe(): number { return "wrong"; }\n')
    for c in cases:
        _,rc,log=build(c)
        result['probes'][c]={'exit':rc,'TS2322':'TS2322' in log}
        assert (rc!=0)==c.endswith('/checked') and ('TS2322' in log)==c.endswith('/checked'), (c,rc,log)
finally:
    entry.write_bytes(original_source)
print('PROBES',result['probes'], flush=True)
def hashes():
    return {str(p.relative_to('out')):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path('out').rglob('*')) if p.name.endswith(('.d.ts','.d.mts','.d.cts'))}
try:
    for i in range(-2,18):
        for j in [0,1,5,2,4,3]:
            c=cases[(j+i)%6]
            ms,rc,log=build(c)
            assert rc==0,(c,rc,log)
            if i==-1:
                files=hashes()
                formats={p.split('/')[0] for p in files}
                assert formats == (set() if c.endswith('/js') else ({'esm','cjs'} if c.startswith('rslib') else {'es','cjs'})), (c,formats)
                result['dts'][c]=files
            if i>=0: result['samples'].append({'round':i+1,'case':c,'wall_ms':ms})
        if i in (0,5,11,17): print('Finished round',i+1,flush=True)
finally:
    plugin.write_bytes(stock)
for c in cases:
    xs=[r['wall_ms'] for r in result['samples'] if r['case']==c]
    q=statistics.quantiles(xs,n=4,method='inclusive')
    result['summary'][c]={'median_ms':statistics.median(xs),'q1_ms':q[0],'q3_ms':q[2],'n':len(xs),'dts_files':len(result['dts'][c])}
for tool in ('rslib','tsdown'):
    assert result['dts'][tool+'/checked']==result['dts'][tool+'/noCheck']
print('BENCH_SUMMARY',json.dumps(result['summary']),flush=True)
Path('aligned-results.json').write_text(json.dumps(result,indent=2)+'\n')
if os.environ.get('GITHUB_STEP_SUMMARY'):
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
        print('| Case | Median ms | Q1–Q3 ms | Declarations |\n|---|---:|---:|---:|',file=f)
        for c,row in result['summary'].items():
            print(f"| {c} | {row['median_ms']:.0f} | {row['q1_ms']:.0f}–{row['q3_ms']:.0f} | {row['dts_files']} |",file=f)
