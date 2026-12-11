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
modes=['sync','async4','cbBridge','cbDirect']
cases=modes+['trace-'+m for m in modes]
for case in cases:
    sync=case.endswith('sync')
    trace=case.startswith('trace-')
    dst=plugin/('dist-'+case)
    shutil.copytree(variants/('base' if sync else 'pr')/'plugin-dts',dst)
    if 'cb' in case:
        helper=dst/'e.js'
        js=helper.read_text()
        old='await promises.writeFile(file, contents);'
        assert js.count(old)==1
        if case.endswith('cbBridge'):
            js=js.replace(old,"""await new Promise((resolve, reject) => {
                node_fs.writeFile(file, contents, error => error ? reject(error) : resolve());
            });""")
        else:
            # Keep the PR's directory cache, lane count and allSettled error drain.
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
current='1000B'
def select(size):
    global current
    if current!=size:
        P('src').rename('src-'+current)
        P('src-'+size).rename('src')
        current=size
metadata={}
sizes=('compact','1000B')
for size in sizes:
    select(size)
    digest=None
    for case in cases:
        run(case)
        files=sorted(P('dist').rglob('*.d.ts'))
        assert len(files)==1000
        bs=[p.stat().st_size for p in files]
        if size=='1000B': assert set(bs)=={1000}
        h=hashlib.sha256()
        for p in files: h.update(str(p).encode()+b'\0'+p.read_bytes()+b'\0')
        if digest is None: digest=h.hexdigest()
        assert digest==h.hexdigest()
    metadata[size]=dict(totalBytes=sum(bs),minBytes=min(bs),medianBytes=statistics.median(bs),maxBytes=max(bs),sha256=digest)
print('FILES',json.dumps(metadata),flush=True)
rows={size:[] for size in sizes}
for i in range(16):
    j=i%len(cases)
    order=cases[j:]+cases[:j]
    if (i//len(cases))%2: order=order[::-1]
    for size in (sizes if i%2==0 else sizes[::-1]):
        select(size)
        rows[size].append({c:run(c) for c in order})
med=statistics.median
out={}
for size,samples in rows.items():
    summary={c:{k:med(r[c][k] for r in samples) for k in ('cli','writer') if samples[0][c][k] is not None} for c in cases}
    paired={}
    for mode in ('cbDirect','cbBridge'):
        for baseline in ('async4','sync'):
            for metric in ('cli','writer'):
                prefix='trace-' if metric=='writer' else ''
                ds=[r[prefix+mode][metric]-r[prefix+baseline][metric] for r in samples]
                paired[mode+'-'+baseline+'-'+metric]={'median':med(ds),'positive':sum(d>0 for d in ds)}
    print('RESULT',size,json.dumps(summary),json.dumps(paired),flush=True)
    out[size]=dict(summaryMs=summary,paired=paired,samplesMs=samples,metadata=metadata[size])
P('writer.json').write_text(json.dumps(out,indent=2))
