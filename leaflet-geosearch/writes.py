import os, json, time, statistics, hashlib, shutil, subprocess, sys
from pathlib import Path
p=Path('node_modules/rsbuild-plugin-dts/dist/e.js')
original=p.read_text()
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
def patch(mode,probe):
    s=original
    start=s.index('async function redirectDtsImports(')
    end=s.index('function processSourceEntry',start)
    part=s[start:end]
    if mode!='original':
        part=once(part,'matchPath, outDir, rootDir) {','matchPath, outDir, rootDir, enqueue) {')
        part=once(part,'await promises.writeFile(dtsFile, code.toString())','enqueue(dtsFile, code.toString())')
        part=once(part,'    await Promise.all(dtsFiles.map(', '    const pending = [];\n    const enqueue = (file, content) => pending.push([file, content]);\n    await Promise.all(dtsFiles.map(')
        part=once(part,'matchPath, dir, rootDir);','matchPath, dir, rootDir, enqueue);')
        insertion='    const write = async ([file, content]) => { try { await promises.writeFile(file, content); } catch(error) { logger.error(`Failed to rename declaration file ${file}: ${error}`); } };\n'
        insertion+=('    await Promise.all(pending.map(write));\n' if mode=='batch' else '    for (const item of pending) await write(item);\n')
        part=once(part,'    }));\n}', '    }));\n'+insertion+'}')
    if probe:
        part=part.replace('await promises.writeFile(', 'await observedWrite(')
        part=once(part,'    let matchPath;', '    const begin = performance.now();\n    let matchPath;')
        part=part.rstrip()
        assert part.endswith('}')
        part=part[:-1]+'''    console.log('WRITE_PROBE ' + JSON.stringify({pid:process.pid,dir,files:dtsFiles.length,count,peak,postMs:performance.now()-begin}));
}
'''
        part='''let count=0, active=0, peak=0;
async function observedWrite(file,content) {
    count++; active++; peak=Math.max(peak,active);
    try { return await promises.writeFile(file,content); } finally { active--; }
}
'''+part
    return s[:start]+part+s[end:]
modes=['original','batch','serial']
env={**os.environ,'CI':'true','DTS':'1','DTS_COUNT':'2','FORMATS':'esm,cjs,umd','MINIFY':'1','TSCONFIG':'./tsconfig.types.ts7.json','NODE_DISABLE_COMPILE_CACHE':'1'}
def build(mode,probe=False,fail=False):
    p.write_text(patch(mode,probe))
    shutil.rmtree('out',ignore_errors=True)
    t=time.perf_counter_ns()
    r=subprocess.run(['node','node_modules/@rslib/core/bin/rslib.js','build'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    ms=(time.perf_counter_ns()-t)/1e6
    log=r.stdout.decode(errors='replace')
    assert (r.returncode!=0)==fail and ('TS2322' in log)==fail,(mode,r.returncode,log)
    return ms,log
def hashes():
    return {str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in sorted(Path('out').rglob('*.d.ts'))}
result={'probe':{},'samples':{},'stats':{},'diagnostics':{},'hashes':None}
src=Path('src/index.ts')
src0=src.read_bytes()
try:
    clean=None
    for m in modes:
        _,log=build(m,True)
        probes=[json.loads(l.split('WRITE_PROBE ',1)[1]) for l in log.splitlines() if 'WRITE_PROBE ' in l]
        assert len(probes)==2,log
        result['probe'][m]=probes
        h=hashes()
        if clean is None: clean=h
        assert len(h)==52 and h==clean
    print('WRITE_PROBES',json.dumps(result['probe']),flush=True)
    result['hashes']=clean
    src.write_bytes(src0+b'\nexport function dtsWriteProbe(): number { return "wrong"; }\n')
    for m in modes:
        build(m,fail=True)
        result['diagnostics'][m]='nonzero and TS2322'
    src.write_bytes(src0)
    result['samples']={m:[] for m in modes}
    import itertools
    orders=list(itertools.permutations(modes))
    for i in range(-2,int(os.environ.get('BENCH_ROUNDS','24'))):
        for m in orders[i%6]:
            elapsed,_=build(m)
            if i>=0: result['samples'][m].append(elapsed)
    for m,x in result['samples'].items():
        q=statistics.quantiles(x,method='inclusive')
        result['stats'][m]={'median':statistics.median(x),'q1':q[0],'q3':q[2],'n':len(x)}
    print('WRITE_STATS',json.dumps(result['stats']),flush=True)
    Path('write-results.json').write_text(json.dumps(result,indent=2)+'\n')
finally:
    p.write_text(original)
    src.write_bytes(src0)
