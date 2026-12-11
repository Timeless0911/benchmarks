import hashlib
import itertools
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import time
from pathlib import Path as P

core=P('node_modules/@rslib/core')
plugin=P('node_modules/rsbuild-plugin-dts')
variants=P(os.environ['VARIANTS'])
shutil.rmtree(core/'dist')
shutil.copytree(variants/'base/core',core/'dist')
shutil.copyfile(variants/'base/rslib.js',core/'bin/rslib.js')
shutil.rmtree(plugin/'dist')
modes=['sync','async4','async8','async16','async32']
cases=modes+['trace-'+m for m in modes]
for case in cases:
    sync=case.endswith('sync')
    trace=case.startswith('trace-')
    dst=plugin/('dist-'+case)
    shutil.copytree(variants/('base' if sync else 'pr')/'plugin-dts',dst)
    if not sync:
        limit=int(case.split('async')[-1])
        helper=dst/'e.js'
        js=helper.read_text()
        old='Math.min(files.size, availableParallelism(), 4)'
        assert js.count(old)==1
        helper.write_text(js.replace(old, f'Math.min(files.size, {limit})'))
    if not trace: continue
    f=dst/'apiNew.js'
    code=f.read_text()
    # Find the source writer after declaration redirect has finished.
    key='const createdDirectories = new Set();' if sync else 'await writeOutputFiles(outputFiles);'
    assert code.count(key)==1,(f,key,code[code.find('const outputFiles'):][-2000:])
    end='const format = (diagnostic)'
    assert code.count(end)==1 and code.index(end)>code.index(key)
    code=code.replace(key,'const writerStart = performance.now();\n        '+key)
    code=code.replace(end,'console.log("WALL_WRITER_MS", performance.now() - writerStart, outputFiles.size);\n        '+end)
    f.write_text(code)
env=dict(os.environ,CI='true',NODE_DISABLE_COMPILE_CACHE='1',NO_COLOR='1')
def run(case):
    link=plugin/'dist'
    link.unlink(missing_ok=True)
    link.symlink_to('dist-'+case,target_is_directory=True)
    shutil.rmtree('dist',ignore_errors=True)
    start=time.perf_counter_ns()
    proc=subprocess.run(['node',str(core/'bin/rslib.js'),'build'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    wall=(time.perf_counter_ns()-start)/1e6
    assert not proc.returncode,proc.stdout
    m=re.findall(r'WALL_WRITER_MS ([\d.]+) (\d+)',proc.stdout)
    assert len(m)==int(case.startswith('trace-')),proc.stdout
    if m: assert int(m[0][1])==1000
    return dict(cli=wall,writer=float(m[0][0]) if m else None)
digest=None
for c in cases:
    run(c)
    files=sorted(P('dist').rglob('*.d.ts'))
    assert len(files)==1000
    sizes=[p.stat().st_size for p in files]
    assert set(sizes)=={1000}
    h=hashlib.sha256()
    for p in files: h.update(str(p).encode()+b'\0'+p.read_bytes()+b'\0')
    if digest is None: digest=h.hexdigest()
    assert digest==h.hexdigest()
print('FILES',len(sizes),sum(sizes),statistics.median(sizes),max(sizes),flush=True)
# Rotate and reverse position-balanced orders across rounds.
rows=[]
# Each of the 10 cases occupies every position twice; reverse the second cycle.
offsets=[0,1,9,2,8,3,7,4,6,5]
for i in range(20):
    order=[cases[(n+i)%len(cases)] for n in offsets]
    if i>=10: order.reverse()
    rows.append({c:run(c) for c in order})
med=statistics.median
def summarize(values):
    q=statistics.quantiles(values,n=4,method='inclusive')
    return dict(median=round(med(values),3),q1=round(q[0],3),q3=round(q[2],3))
summary={}
for mode in modes:
    result={}
    for metric in ('writer','cli'):
        prefix='trace-' if metric=='writer' else ''
        values=[r[prefix+mode][metric] for r in rows]
        ds=[v-r[prefix+'sync'][metric] for v,r in zip(values,rows)]
        result[metric]=summarize(values)
        result[metric].update(pairedDiffMs=round(med(ds),3),fasterRounds=sum(d<0 for d in ds))
    summary[mode]=result
print('SUMMARY',json.dumps(summary),flush=True)
P('writer.json').write_text(json.dumps(dict(summary=summary,samples=rows,sha256=digest,totalBytes=sum(sizes),rounds=len(rows)),indent=2))
