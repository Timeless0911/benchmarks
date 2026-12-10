import os,subprocess,json,statistics,shutil,random,re
from pathlib import Path
from collections import defaultdict
from benchmark import run
stats=[]; common=[]
for i in range(6):
 for tool in (['rslib','tsdown'] if i%2==0 else ['tsdown','rslib']):
  for mode in ('default','skip','js'):
   if mode=='skip' and tool=='tsdown':continue
   env={**os.environ,'NODE_OPTIONS':'--import ./instrument.mjs','TRACE':'1','DTS':'0' if mode=='js' else '1'}
   if mode=='skip':env['TSCONFIG']='./tsconfig.skip.json'
   shutil.rmtree('out',ignore_errors=True)
   cmd=['node','node_modules/.bin/'+tool]+(['build'] if tool=='rslib' else [])
   p=subprocess.run(cmd,capture_output=True,text=True,env=env)
   if p.returncode:raise RuntimeError(p.stderr)
   marks=[json.loads(l.split(' ',1)[1]) for l in p.stderr.splitlines() if l.startswith('TRACE ')]
   det=defaultdict(float)
   for l in p.stderr.splitlines():
    if l.startswith('DETAIL '):
     k,v=json.loads(l[7:]);det[k]+=v
   if i:stats.append([tool,mode,dict(det),marks])
  js=run(tool,'js')[2]
  # Same tsc program after the JS build, preserving JS outputs.
  import time
  t=time.perf_counter()
  subprocess.run(['node','node_modules/typescript/bin/tsc','-p','tsconfig.types.json','--outDir','out/types'],check=True,capture_output=True)
  if i:common.append([tool,js,(time.perf_counter()-t)*1000])
Path('stages.json').write_text(json.dumps(stats));Path('common.json').write_text(json.dumps(common))
for t in ['rslib','tsdown']:
 for m in ['default','skip','js']:
  group=[x for x in stats if x[:2]==[t,m]]
  if not group:continue
  print(t,m,{k:round(statistics.median(x[2][k] for x in group)) for k in group[0][2]})
  for label, left,right in [('node-to-config',None,['config-eval']),('config-to-build',['config-eval'],['esm:beforeRun','buildStart']),('build-to-write',['esm:beforeRun','buildStart'],['esm:done','umd:done','cjs:done','writeBundle'])]:
   def val(marks):return max(v for k,v in marks if k in right) - (min(v for k,v in marks if k in left) if left else 0)
   print(label,round(statistics.median(val(x[3]) for x in group)))
 print('same emitter total',round(statistics.median(a+b for tool,a,b in common if tool==t)))
