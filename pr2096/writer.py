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
cases=['sync','async4','trace-sync','trace-async4','trace-async1']
for case in cases:
    sync=case.endswith('sync')
    trace=case.startswith('trace-')
    dst=plugin/('dist-'+case)
    shutil.copytree(variants/('base' if sync else 'pr')/'plugin-dts',dst)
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
    if case.endswith('async1'):
        matches=0
        for helper in dst.glob('*.js'):
            txt=helper.read_text()
            txt,n=re.subn(r'Math\.min\(files\.size,\s*availableParallelism\(\),\s*4\)', '1', txt)
            if n: helper.write_text(txt)
            matches+=n
        assert matches==1,matches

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
    h=hashlib.sha256()
    for p in files: h.update(str(p).encode()+b'\0'+p.read_bytes()+b'\0')
    if digest is None: digest=h.hexdigest()
    assert digest==h.hexdigest()
print('FILES',len(sizes),sum(sizes),statistics.median(sizes),max(sizes),flush=True)
# Rotate and reverse position-balanced orders across rounds.
rows=[]
for i in range(20):
    j=i%5
    order=cases[j:]+cases[:j]
    if (i//5)%2: order=order[::-1]
    rows.append({c:run(c) for c in order})
med=statistics.median
summary={c:{k:med([r[c][k] for r in rows]) for k in ('cli','writer') if rows[0][c][k] is not None} for c in cases}
def paired(a,b,k):
    ds=[r[a][k]-r[b][k] for r in rows]
    rng=random.Random(7)
    boot=sorted(med(rng.choices(ds,k=len(ds))) for _ in range(10000))
    return dict(median=med(ds),positive=sum(d>0 for d in ds),interval=[boot[250],boot[9749]])
diffs=dict(cleanCli4MinusSync=paired('async4','sync','cli'),writer4MinusSync=paired('trace-async4','trace-sync','writer'),writer1Minus4=paired('trace-async1','trace-async4','writer'))
print('SUMMARY',json.dumps(summary),flush=True)
print('DIFFS',json.dumps(diffs),flush=True)
P('writer.json').write_text(json.dumps(dict(summary=summary,diffs=diffs,samples=rows,sha256=digest,totalBytes=sum(sizes),medianBytes=med(sizes)),indent=2))
