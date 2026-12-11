import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import time

fixture = Path.cwd().name
tools = ('base', 'pr', 'tsdown')
target = Path('out' if fixture == 'leaflet' else 'dist')
env = dict(os.environ, CI='true', NODE_DISABLE_COMPILE_CACHE='1', NO_COLOR='1',
           DTS='1', DTS_COUNT='2', FORMATS='esm,cjs,umd', MINIFY='1', TSCONFIG='./tsconfig.bench.json')
packages = [Path('node_modules', p) for p in ('@rslib/core', 'rsbuild-plugin-dts')]
variants = Path(os.environ['VARIANTS'])
for module, package in zip(('core', 'plugin-dts'), packages):
    shutil.rmtree(package/'dist')
    for name in ('base','pr'):
        shutil.copytree(variants/name/module, package/('dist-'+name))
    if module=='core':
        shutil.copyfile(variants/'base'/'rslib.js', package/'bin/rslib.js')

def run(tool, bad=False):
    if tool != 'tsdown':
        for p in packages:
            link=p/'dist'
            link.unlink(missing_ok=True)
            link.symlink_to('dist-'+tool, target_is_directory=True)
    shutil.rmtree(target,ignore_errors=True)
    cmd = ['node', 'node_modules/tsdown/dist/run.mjs'] if tool=='tsdown' else ['node','node_modules/@rslib/core/bin/rslib.js','build']
    start = time.perf_counter_ns()
    r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE, stderr=subprocess.STDOUT,text=True)
    ms=(time.perf_counter_ns()-start)/1e6
    if bad:
        assert r.returncode and ('TS2322' in r.stdout or 'is not assignable to type' in r.stdout), (fixture,tool,r.returncode,r.stdout[-5000:])
    else:
        assert r.returncode==0,(fixture,tool,r.stdout[-5000:])
    return ms

def outputs():
    files=sorted(f for f in target.rglob('*') if f.is_file())
    decl=[f for f in files if f.name.endswith(('.d.ts','.d.mts','.d.cts'))]
    h=hashlib.sha256()
    for f in files:
        h.update(str(f.relative_to(target)).encode()+b'\0'+hashlib.sha256(f.read_bytes()).digest())
    return {'declFiles':len(decl),'totalFiles':len(files),'sha256':h.hexdigest(),
            'formats':sorted({f.relative_to(target).parts[0] for f in decl}) if fixture=='leaflet' else ['esm']}

def probe(tool):
    p=Path('src/index.ts')
    original=p.read_bytes()
    try:
        p.write_bytes(original+b'\nexport function typecheckProbe(): number { return "wrong"; }\n')
        run(tool,bad=True)
    finally:
        p.write_bytes(original)
    run(tool)
    out=outputs()
    if fixture=='leaflet':
        assert set(out['formats'])==({'cjs','es'} if tool=='tsdown' else {'cjs','esm'}),out
    else:
        assert out['declFiles']==(1 if tool=='tsdown' else 1000),out
        entry,=[f for f in target.glob('index.d.*') if f.suffix in ('.ts','.mts')]
        spec='./'+str(entry).replace('.d.ts','.js').replace('.d.mts','.mjs')
        Path('consumer.ts').write_text('import * as lib from "'+spec+'";\n'+'\n'.join(f'const v{i}: lib.Item{i} = lib.item{i};' for i in range(999)))
        opts=json.loads(Path('tsconfig.json').read_text())['compilerOptions']
        for k in ('declaration','declarationMap','rootDir'):opts.pop(k)
        Path('consumer.json').write_text(json.dumps({'compilerOptions':dict(opts,noEmit=True),'files':['consumer.ts']}))
        subprocess.run(['node','node_modules/typescript/bin/tsc','-p','consumer.json'],env=env,check=True)
    return out

versions={p:json.loads(Path('node_modules',p,'package.json').read_text())['version'] for p in ('typescript','tsdown','rolldown-plugin-dts','@rslib/core','rsbuild-plugin-dts','@rsbuild/core')}
assert versions['typescript']=='7.1.1-rc'
meta={t:probe(t) for t in tools}
assert meta['base']==meta['pr'],meta
print('VERIFIED',fixture,meta,flush=True)
orders=list(itertools.permutations(tools))
rows=[]
for i in range(24):
    rows.append({t:run(t) for t in orders[i % len(orders)]})
summary={t:round(statistics.median(row[t] for row in rows),2) for t in tools}
gains=[row['base']-row['pr'] for row in rows]
report=dict(fixture=fixture,versions=versions,base='1a85b025e35aa8b174dc8b68e661a50bb8ee984b',head='f438058f5e682453ac090b7df5f8ee6ccac418da',node=subprocess.check_output(['node','-v'],text=True).strip(),cpus=int(subprocess.check_output(['node','-p',"require('node:os').availableParallelism()"],text=True)),outputs=meta,medians=summary,pairedGain=statistics.median(gains),wins=sum(x>0 for x in gains),samplesMs=rows)
Path('results.json').write_text(json.dumps(report,indent=2))
print('RESULT',fixture,json.dumps({k:v for k,v in report.items() if k not in ('samplesMs','outputs','versions')}),flush=True)
