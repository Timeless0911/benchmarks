import hashlib, itertools, json, os, pathlib, shutil, statistics, subprocess, time
from pathlib import Path as P

src = P('src')
exports = []
for i in range(999):
    key = f'group{i // 50:02}/item{i:03}'
    file = src / (key + '.ts')
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f'export interface Item{i} {{ id: number; label: string }}\n'
                    f'export const item{i}: Item{i} = {{ id: {i}, label: "item{i}" }};\n')
    exports.append(f'export * from "./{key}";')
(src/'index.ts').write_text('\n'.join(exports))
opts = dict(module='ESNext', moduleResolution='bundler', target='ES2022', types=[], strict=True, declaration=True, declarationMap=False, rootDir='src', skipLibCheck=False, noCheck=False)
P('tsconfig.json').write_text(json.dumps({'compilerOptions': opts, 'include':['src']}))
helper = P('node_modules/rsbuild-plugin-dts/dist/e.js')
orig = helper.read_text()
anchor = 'async function rewriteDtsExtensions(cwd, dir, dtsExtension, bundle, hasDeclarationMap = false) {\n    if (bundle) return;'
assert orig.count(anchor) == 1
patch = orig.replace(anchor, anchor.replace('if (bundle)', 'if (bundle || dtsExtension === ".d.ts")'))
tools = ['original','patched','tsdown']
env = dict(os.environ, CI='true', NODE_DISABLE_COMPILE_CACHE='1', NO_COLOR='1')
def run(tool, invalid=False):
    helper.write_text(patch if tool == 'patched' else orig)
    shutil.rmtree('dist', ignore_errors=True)
    cli = ['node','node_modules/tsdown/dist/run.mjs'] if tool=='tsdown' else ['node','node_modules/@rslib/core/bin/rslib.js','build']
    start = time.perf_counter()
    proc = subprocess.run(cli, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,text=True)
    ms = (time.perf_counter()-start)*1000
    if invalid:
        assert proc.returncode != 0 and ('2322' in proc.stdout or 'is not assignable to type' in proc.stdout),proc.stdout[-3500:]
    else:
        assert proc.returncode == 0,proc.stdout[-3500:]
    return ms
def verify_output():
    files = sorted(p for p in P('dist').rglob('*') if p.is_file())
    decls = [f for f in files if f.name.endswith(('.d.ts','.d.mts','.d.cts'))]
    entry, = [f for f in decls if f.name in ('index.d.ts','index.d.mts')]
    spec = './'+str(entry).replace('.d.ts','.js').replace('.d.mts','.mjs')
    P('consumer.ts').write_text(f'import * as lib from "{spec}";\n'+'\n'.join(f'const v{i}: lib.Item{i}=lib.item{i};' for i in range(999)))
    consumer_opts = {k:v for k,v in opts.items() if k not in ('declaration','declarationMap','rootDir')}
    P('consumer.json').write_text(json.dumps({'compilerOptions':dict(consumer_opts,noEmit=True),'files':['consumer.ts']}))
    subprocess.run(['node','node_modules/typescript/bin/tsc','-p','consumer.json'],env=env,check=True)
    h=hashlib.sha256()
    for f in files: h.update(str(f).encode()+b'\0'+hashlib.sha256(f.read_bytes()).digest())
    return dict(declarations=len(decls),files=len(files),tree=h.hexdigest())
versions={k:json.loads(P('node_modules',k,'package.json').read_text())['version'] for k in ['@rslib/core','rsbuild-plugin-dts','tsdown','rolldown-plugin-dts','typescript']}
meta={}
for tool in tools:
    broken=src/'group00/item000.ts'
    valid=broken.read_text()
    broken.write_text(valid+'\nexport function broken(): number { return "wrong"; }\n')
    try: run(tool,invalid=True)
    finally: broken.write_text(valid)
    run(tool)
    meta[tool]=verify_output()
assert meta['original']==meta['patched'],meta
print('VERIFIED',versions,meta,flush=True)
rows=[]
orders=list(itertools.permutations(tools))
for i in range(int(os.getenv('ROUNDS','12'))):
    row={tool:run(tool) for tool in orders[i%6]}
    rows.append(row)
helper.write_text(orig)
med={t:round(statistics.median(r[t] for r in rows),2) for t in tools}
delta=[r['patched']-r['tsdown'] for r in rows]
out=dict(versions=versions,node=subprocess.check_output(['node','-v'],text=True).strip(),outputs=meta,mediansMs=med,pairedMedianDiffMs=statistics.median(delta),samplesMs=rows)
P('results.json').write_text(json.dumps(out,indent=2))
print('RESULT',versions['typescript'], med, out['pairedMedianDiffMs'], flush=True)
