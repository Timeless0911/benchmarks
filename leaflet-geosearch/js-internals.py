import json
from pathlib import Path
import os
import subprocess
import shutil
import statistics

def instrument(path, replacements):
    source = path.read_text()
    for anchor, position, label in replacements:
        assert source.count(anchor) == 1, anchor
        mark = "process.stderr.write('INNER '+JSON.stringify(['" + label + "',performance.now()])+'\\n');"
        source = source.replace(anchor, mark + anchor if position == 'before' else anchor + mark)
    path.write_text(source)

instrument(Path('node_modules/@rslib/core/dist/index.js'), [
    ('const { environments } = await composeRsbuildEnvironments(config);\n        const rsbuildInstance = await createRsbuildInstance(options, \'production\'', 'before', 'compose-start'),
    ('const rsbuildInstance = await createRsbuildInstance(options, \'production\', pruneEnvironments(environments, buildOptions.lib));', 'before', 'compose-end'),
    ('const buildResult = await rsbuildInstance.build({', 'before', 'create-rsbuild-end'),
])
instrument(Path('node_modules/@rspack/core/dist/index.js'), [
    ('this.#rawOptions = (mode = options.mode', 'before', 'raw-start'),
    ('let instanceBinding = rspackRequire("@rspack/binding");','before','raw-end'),
    ('this.#instance = new instanceBinding.JsCompiler(', 'before', 'native-start'),
    ('}, Cache.__to_binding(this.cache), bindingHelpers), callback(null, this.#instance);','after','constructor-plus-build-return'),
])
# Capture the return of the constructor, before starting the build callback.
p=Path('node_modules/@rspack/core/dist/index.js')
s=p.read_text()
key='}, Cache.__to_binding(this.cache), bindingHelpers), callback(null, this.#instance);'
p.write_text(s.replace(key, key.replace(', callback', ", process.stderr.write('INNER '+JSON.stringify(['native-end',performance.now()])+'\\n'), callback")))

rows=[]
for i in range(8):
    for formats in ['esm','esm,cjs,umd']:
        shutil.rmtree('out',ignore_errors=True)
        r=subprocess.run(['node','node_modules/.bin/rslib','build'],env={**os.environ,'TRACE':'1','DTS':'0','FORMATS':formats},capture_output=True,text=True,check=True)
        marks=[json.loads(line[6:]) for line in r.stderr.splitlines() if line.startswith(('INNER ','TRACE '))]
        if i: rows.append([formats,marks])
Path('js-internals.json').write_text(json.dumps(rows))
for formats in ['esm','esm,cjs,umd']:
    for a,b in [('compose-start','compose-end'),('compose-end','create-rsbuild-end'),('raw-start','raw-end'),('raw-end','native-start'),('native-start','native-end'),('native-end','constructor-plus-build-return')]:
        samples=[]
        for f,marks in rows:
            if f!=formats:continue
            starts=[v for k,v in marks if k==a]
            ends=[v for k,v in marks if k==b]
            samples.append(sum(y-x for x,y in zip(starts,ends)))
        print(formats,a,b,round(statistics.median(samples),2))
