import hashlib
import json
import os
import pathlib
import platform
import random
import shutil
import statistics
import subprocess
import time

P = pathlib.Path
source = P('src')
source.mkdir(exist_ok=True)
exports = []
for i in range(999):
    key = f'group{i // 50:02}/item{i:03}'
    target = source / (key + '.ts')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f'export interface Item{i} {{ id: number; label: string }}\n'
                      f'export const item{i}: Item{i} = {{ id: {i}, label: "item{i}" }};\n')
    exports.append(f'export * from "./{key}";')
(source/'index.ts').write_text('\n'.join(exports))

package = P('node_modules/rsbuild-plugin-dts/dist')
helper = package / 'e.js'
backend = package / 'ts7Executable.js'
original = helper.read_text()
backend_original = backend.read_text()
anchor = 'async function rewriteDtsExtensions(cwd, dir, dtsExtension, bundle, hasDeclarationMap = false) {\n    if (bundle) return;'
assert original.count(anchor) == 1
patched = original.replace(anchor, anchor.replace('if (bundle)', 'if (bundle || dtsExtension === ".d.ts")'))
call = 'await rewriteDtsExtensions(cwd, declarationDir, dtsExtension, bundle, tsConfigResult.options.declarationMap);'
assert backend_original.count(call) == 1
probe = 'const auditStart = process.hrtime.bigint();\n    ' + call + '\n    console.log("REWRITE_NS", String(process.hrtime.bigint() - auditStart));'
rounds = int(os.getenv('ROUNDS', '24'))
phase_rounds = int(os.getenv('PHASE_ROUNDS', '6'))
env = dict(os.environ, CI='true', NODE_DISABLE_COMPILE_CACHE='1')
cli = ['node','node_modules/@rslib/core/bin/rslib.js','build']
def tree_digest(maps):
    root = P('dist')
    dts = sorted(root.rglob('*.d.ts'))
    dmaps = sorted(root.rglob('*.d.ts.map'))
    assert len(dts) == 1000 and len(dmaps) == 1000 * maps, (len(dts),len(dmaps))
    files = sorted(p for p in root.rglob('*') if p.is_file())
    h = hashlib.sha256()
    for f in files:
        h.update(f.relative_to(root).as_posix().encode() + b'\0' + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()

def run(patch, instrument):
    helper.write_text(patched if patch else original)
    backend.write_text(backend_original.replace(call,probe) if instrument else backend_original)
    shutil.rmtree('dist',ignore_errors=True)
    begin=time.perf_counter_ns()
    p=subprocess.run(cli,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    elapsed=(time.perf_counter_ns()-begin)/1e6
    assert p.returncode==0,p.stdout
    stages=[int(l.split()[-1])/1e6 for l in p.stdout.splitlines() if 'REWRITE_NS' in l]
    assert len(stages)==int(instrument),p.stdout
    return stages[0] if instrument else elapsed

def summarize(rows):
    diffs=[r['original']-r['patched'] for r in rows]
    rng=random.Random(2002)
    medians=sorted(statistics.median(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    return {'originalMedian':statistics.median(r['original'] for r in rows),
            'patchedMedian':statistics.median(r['patched'] for r in rows),
            'pairedSavingMedian':statistics.median(diffs),'wins':sum(v>0 for v in diffs),
            'pairs':len(rows),'pairedBootstrap95':[medians[249],medians[9749]]}
out={'platform':platform.platform(),'node':subprocess.check_output(['node','-v'],text=True).strip(),'versions':{k:json.loads(P('node_modules',k,'package.json').read_text())['version'] for k in ['@rslib/core','rsbuild-plugin-dts','typescript']},'cases':{}}
try:
    for maps in [False,True]:
        P('tsconfig.json').write_text(json.dumps({'compilerOptions':{'module':'ESNext','moduleResolution':'bundler','target':'ES2022','types':[],'strict':True,'declaration':True,'declarationMap':maps,'rootDir':'src'},'include':['src']}))
        data={'dts':1000,'maps':1000*maps}
        out['cases'][str(maps)]=data
        digest=None
        for stage, n in [('cli',rounds),('rewrite',phase_rounds)]:
            rows=[]
            for i in range(-2,n):
                order=(False,True) if i%2==0 else (True,False)
                row={}
                for patch in order:
                    row['patched' if patch else 'original']=run(patch,stage=='rewrite')
                    h=tree_digest(maps)
                    if digest is None: digest=h
                    assert h==digest,(maps,i,patch,h,digest)
                if i>=0:rows.append(row)
            data[stage]={'samplesMs':rows,'summaryMs':summarize(rows)}
            print('RESULT',maps,stage,json.dumps(data[stage]['summaryMs']),flush=True)
        data['outputTreeSha256']=digest
        P('results.json').write_text(json.dumps(out,indent=2))
finally:
    helper.write_text(original)
    backend.write_text(backend_original)
