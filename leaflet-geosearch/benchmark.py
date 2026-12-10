import os,json,subprocess,time,random,statistics,shutil,sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
tools=['rslib','tsdown']
scenarios=['default','js','esm-js','no-min-js','skip','strictlibs']
rounds=int(os.getenv('ROUNDS','7'))
def run(tool,scenario,trace=False):
    if scenario=='trace': scenario='js'
    env={**os.environ,'DTS':str(int(scenario in ['default','skip','strictlibs'])),'MINIFY':str(int(scenario!='no-min-js')),'FORMATS':'esm' if scenario=='esm-js' else 'esm,cjs,umd'}
    if scenario in ['skip','strictlibs']:env['TSCONFIG']='./tsconfig.'+scenario+'.json'
    if trace:env['TRACE']='1'
    shutil.rmtree('out',ignore_errors=True)
    cmd=['node','node_modules/.bin/'+tool]+(['build'] if tool=='rslib' else [])
    if tool=='tsc':cmd=['node','node_modules/typescript/bin/tsc','-p','tsconfig.types.json','--outDir','out/types']
    start=time.perf_counter()
    p=subprocess.run(cmd,env=env,capture_output=True,text=True)
    ms=(time.perf_counter()-start)*1000
    if p.returncode or 'error   ' in p.stderr.lower() or 'error   ' in p.stdout.lower():raise RuntimeError(p.stdout+p.stderr)
    marks=[json.loads(line.split('TRACE ')[1]) for line in p.stderr.splitlines() if line.startswith('TRACE ')]
    return [tool,scenario,ms,marks]
if __name__=='__main__':
    raw=[]
    pairs=[(t,s) for t in tools for s in scenarios]+[('tsc','tsc')]
    for i in range(rounds+1):
        random.Random(105+i).shuffle(pairs)
        for t,s in pairs:
            result=run(t,s)
            if i:raw.append(result)
        print('round',i,flush=True)
        Path('timings.json').write_text(json.dumps(raw))
    for t,s in sorted(pairs):
        a=[round(r[2]) for r in raw if r[:2]==[t,s]]
        print(t,s,statistics.median(a),a)
