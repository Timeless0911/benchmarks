import os,json,subprocess,statistics,hashlib
from pathlib import Path
from benchmark import run
expected={str(f.relative_to('verified-rslib')):hashlib.sha256(f.read_bytes()).hexdigest() for f in Path('verified-rslib').rglob('*.d.ts')}
data=[]
for i in range(6):
 for mode in (['base','omit','nocheck'] if i%2==0 else ['nocheck','omit','base']):
  env={**os.environ,'NODE_OPTIONS':'--import ./instrument.mjs','TRACE':'1','DTS':'1','OMIT_DIAGNOSTICS':str(int(mode=='omit')),'TSCONFIG':'./tsconfig.nocheck.json' if mode=='nocheck' else './tsconfig.types.json'}
  from time import perf_counter
  from shutil import rmtree
  rmtree('out',ignore_errors=True)
  start=perf_counter();p=subprocess.run(['node','node_modules/.bin/rslib','build'],capture_output=True,text=True,env=env,check=True);ms=(perf_counter()-start)*1000
  assert {str(f.relative_to('out')):hashlib.sha256(f.read_bytes()).hexdigest() for f in Path('out').rglob('*.d.ts')}==expected
  det=dict(json.loads(l[7:]) for l in p.stderr.splitlines() if l.startswith('DETAIL '))
  if i:data.append([mode,ms,det])
Path('verify-emit.json').write_text(json.dumps(data))
for mode in ['base','omit','nocheck']:
 a=[r for r in data if r[0]==mode]
 print(mode,round(statistics.median(r[1] for r in a)),{k:round(statistics.median(r[2][k] for r in a)) for k in a[0][2]})
