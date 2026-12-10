import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import time
from pathlib import Path

lib = Path('node_modules/@rslib/core/dist/index.js')
build = Path('node_modules/@rsbuild/core/dist/m.js')
pack = Path('node_modules/@rspack/core/dist/index.js')
original = {path: path.read_text() for path in (lib, build, pack)}

def sub(source, old, new):
    assert source.count(old) == 1, old
    return source.replace(old, new)

def variant(case):
    l,b,p = (original[path] for path in (lib,build,pack))
    if case in ('inputs','combined'):
        l=sub(l,'root = process.cwd(), sharedPlugins) {','root = process.cwd(), sharedPlugins, inputs) {')
        l=sub(l,'const pkgJson = readPackageJson(root);','const pkgJson = inputs.pkgJson;')
        l=sub(l,'await loadTsconfig(root, config.source?.tsconfigPath);','await inputs.tsconfig(config.source?.tsconfigPath);')
        l=sub(l,'const libConfigPromises = libConfigsArray.map',"""const configs = new Map();
    const inputs = { pkgJson: readPackageJson(root ?? process.cwd()), tsconfig(path = 'tsconfig.json') {
        const key = node_path.resolve(root ?? process.cwd(), path);
        if (!configs.has(key)) configs.set(key, loadTsconfig(root ?? process.cwd(), path));
        return configs.get(key);
    }};
    const libConfigPromises = libConfigsArray.map""")
        l=sub(l,'? index : null, root, sharedPlugins);','? index : null, root, sharedPlugins, inputs);')
    if case in ('hooks','combined'):
        l=sub(l,"compiler.hooks.afterCompile.tap(EntryChunkPlugin_PLUGIN_NAME,", "if (null !== this.contextToWatch) compiler.hooks.afterCompile.tap(EntryChunkPlugin_PLUGIN_NAME,")
        anchor='        compiler.hooks.make.tap(EntryChunkPlugin_PLUGIN_NAME, (compilation)=>{\n            compilation.hooks.chunkAsset'
        l=sub(l,anchor,'        if (!this.enabledImportMetaUrlShim) return;\n'+anchor)
    if case in ('clone','combined'):
        # Preserve the published fallback for other cloneDeep callers. The hot call sites
        # only clone plain objects. Nested arrays, functions and instances keep their identity.
        anchor="    if (void 0 === x) return isPlainObject(y) ? cloneDeep(y) : y;"
        helper="""const cloneConfigBranch = object => {
    const copy = {};
    for (const key of [...Object.keys(object), ...Object.getOwnPropertySymbols(object).filter(s => Object.prototype.propertyIsEnumerable.call(object,s))]) {
        if (key in Object.prototype) continue;
        const v = object[key];
        copy[key] = isPlainObject(v) ? cloneConfigBranch(v) : v;
    }
    return copy;
};
"""
        b=sub(b,'let OVERRIDE_PATHS = new Set([',helper+'let OVERRIDE_PATHS = new Set([')
        b=sub(b,anchor,anchor.replace('cloneDeep','cloneConfigBranch'))
        anchor='    if (void 0 === y) return isPlainObject(x) ? cloneDeep(x) : x;'
        b=sub(b,anchor,anchor.replace('cloneDeep','cloneConfigBranch'))
    if case=='regex-count':
        # Only intercept source reads *inside* synchronous JsCompiler construction.
        before='            this.#instance = new instanceBinding.JsCompiler('
        p=sub(p,before,"""            const desc = Object.getOwnPropertyDescriptor(RegExp.prototype,'source');
            const patterns = [];
            Object.defineProperty(RegExp.prototype,'source',{...desc,get(){ const source=desc.get.call(this); patterns.push([source,this.flags]); return source; }});
"""+before)
        anchor='}, Cache.__to_binding(this.cache), bindingHelpers), callback(null, this.#instance);'
        p=sub(p,anchor,anchor.replace(', callback',""", Object.defineProperty(RegExp.prototype,'source',desc), process.stderr.write('REGS '+JSON.stringify(patterns)+'\\n'), callback"""))
    for path,s in zip((lib,build,pack),(l,b,p)):
        path.write_text(s)

def run(case):
    variant(case)
    shutil.rmtree('out',ignore_errors=True)
    start=time.perf_counter()
    r=subprocess.run(['node','node_modules/.bin/rslib','build'],capture_output=True,text=True,env={**os.environ,'DTS':'0','FORMATS':'esm,cjs,umd','MINIFY':'1'},check=True)
    elapsed=(time.perf_counter()-start)*1000
    blobs={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('out').rglob('*')) if p.is_file()}
    assert len(blobs)==6 and sum(p.endswith('.map') for p in blobs)==3, blobs
    return elapsed,blobs,[json.loads(s[5:]) for s in r.stderr.splitlines() if s.startswith('REGS ')]

if __name__=='__main__':
    cases=['baseline','inputs','hooks','clone','combined']
    rows=[]
    _,canonical,patterns=run('regex-count')
    for i in range(int(os.getenv('ROUNDS','32'))+1):
        order=cases.copy()
        random.Random(320+i).shuffle(order)
        row={}
        for case in order:
            ms,blobs,_=run(case)
            assert blobs==canonical,case
            row[case]=ms
        if i:rows.append(row)
    Path('optimize-js.json').write_text(json.dumps({'rows':rows,'sha256':canonical,'regex':patterns}))
    for case in cases:
        print(case,round(statistics.median(row[case] for row in rows),1), 'paired saving',round(statistics.median(row['baseline']-row[case] for row in rows),1))
    print('regex per compiler',list(map(len,patterns)), 'unique overall',len({tuple(p) for ps in patterns for p in ps}))
