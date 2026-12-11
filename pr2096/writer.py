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
modes=['sync','async4','async8','async16','async32','async1000','allFiles'] + [f'cb{k}' for k in (4,8,16,32,1000)]
cases=modes+['trace-'+m for m in modes]
for case in cases:
    sync=case.endswith('sync')
    trace=case.startswith('trace-')
    dst=plugin/('dist-'+case)
    shutil.copytree(variants/('base' if sync else 'pr')/'plugin-dts',dst)
    if not sync:
        helper=dst/'e.js'
        js=helper.read_text()
        if case.endswith('allFiles'):
            begin=js.index('async function writeOutputFiles(files) {')
            end=js.index('\n}',begin)+2
            js=js[:begin]+"""async function writeOutputFiles(files) {
    const directories = new Map();
    const jobs = Array.from(files, async ([file, contents]) => {
        const dir = dirname(file);
        let ready = directories.get(dir);
        if (!ready) {
            ready = promises.mkdir(dir, {recursive: true});
            directories.set(dir, ready);
        }
        await ready;
        await promises.writeFile(file, contents);
    });
    try {
        await Promise.all(jobs);
    } catch (error) {
        await Promise.allSettled(jobs);
        throw error;
    }
}"""+js[end:]
        else:
            limit=int(re.search(r'(\d+)$',case)[1])
            old='Math.min(files.size, availableParallelism(), 4)'
            assert js.count(old)==1
            js=js.replace(old, f'Math.min(files.size, {limit})')
        if 'cb' in case:
            start=js.index('}, async ()=>{',js.index('async function writeOutputFiles(files)'))
            end=js.index('    try {',start)
            js=js[:start]+"""}, () => new Promise((resolve, reject) => {
            function next(error) {
                if (error) { stopped = true; reject(error); return; }
                if (stopped) { resolve(); return; }
                const item = entries.next();
                if (item.done) { resolve(); return; }
                const [file, contents] = item.value;
                const dir = dirname(file);
                let ready = directories.get(dir);
                if (!ready) {
                    ready = promises.mkdir(dir, {recursive: true});
                    directories.set(dir, ready);
                }
                ready.then(() => node_fs.writeFile(file, contents, next)).catch(next);
            }
            next();
        }));
""" + js[end:]
        helper.write_text(js)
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
def run(case,probe=False):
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
    if probe:
        peak=re.findall(r'PENDING_PEAK (\d+)',proc.stdout)
        assert len(peak)==1,proc.stdout
        return int(peak[0])
    return dict(cli=wall,writer=float(m[0][0]) if m else None)
# Count unresolved writeFile calls in separate, untimed validation builds.
peaks={'sync':1}
failed={}
for mode in modes[1:]:
    helper=plugin/('dist-'+mode)/'e.js'
    js=helper.read_text()
    start='async function writeOutputFiles(files) {'
    temp=js.replace(start,start+'\n    let pending=0, peak=0;')
    if mode.startswith('cb'):
        call='() => node_fs.writeFile(file, contents, next)'
        replacement='() => { peak=Math.max(peak, ++pending); node_fs.writeFile(file, contents, error => { --pending; next(error); }); }'
    else:
        call='await promises.writeFile(file, contents);'
        replacement='peak=Math.max(peak,++pending); try {'+call+'} finally {--pending;}'
    assert js.count(start)==js.count(call)==1
    temp=temp.replace(call, replacement)
    end=temp.index('\n}',temp.index(start))
    helper.write_text(temp[:end]+'\n    console.log("PENDING_PEAK", peak);'+temp[end:])
    try:
        peaks[mode]=run(mode,probe=True)
    except AssertionError as e:
        if mode not in ('allFiles','async1000','cb1000') or 'EMFILE' not in str(e): raise
        failed[mode]='EMFILE'
    finally:
        helper.write_text(js)
modes=[m for m in modes if m not in failed]
cases=modes+['trace-'+m for m in modes]
print('PEAKS',peaks,'FAILED',failed,flush=True)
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
# Use one position-balanced cycle.
rows=[]

n=len(cases)
offsets=[0]+[v for i in range(1,n//2) for v in (i,n-i)]+[n//2]
for i in range(n):
    order=[cases[(offset+i)%n] for offset in offsets]
    rows.append({c:run(c) for c in order})
    if (i+1)%6==0: print("ROUNDS",i+1,"/",n,flush=True)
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
comparison={}
if 'async1000' in modes and 'allFiles' in modes:
    for metric in ('writer','cli'):
        prefix='trace-' if metric=='writer' else ''
        delta=[r[prefix+'async1000'][metric]-r[prefix+'allFiles'][metric] for r in rows]
        comparison[metric]=dict(pairedMedian=round(med(delta),3),faster=sum(x<0 for x in delta),n=len(delta))
print('LIMIT_VS_ALL',json.dumps(comparison),flush=True)
paired={}
for k in (4,8,16,32,1000):
    cb,p=f'cb{k}',f'async{k}'
    if cb not in modes or p not in modes: continue
    paired[k]={}
    for metric in ('writer','cli'):
        prefix='trace-' if metric=='writer' else ''
        delta=[r[prefix+cb][metric]-r[prefix+p][metric] for r in rows]
        paired[k][metric]=dict(pairedMedian=round(med(delta),3),faster=sum(x<0 for x in delta),n=len(delta))
print('CALLBACK_VS_PROMISE',json.dumps(paired),flush=True)
print('SUMMARY',json.dumps(summary),flush=True)
P('writer.json').write_text(json.dumps(dict(summary=summary,limitVsAll=comparison,callbackVsPromise=paired,peaks=peaks,failed=failed,samples=rows,sha256=digest,totalBytes=sum(sizes),rounds=len(rows)),indent=2))
