import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import tempfile
import time

tools = ['rslib', 'tsdown']
tiny = {'BENCH_ENTRY': './tiny.ts'}
cases = {
    'triple': {}, 'esm': {'FORMATS': 'esm'}, 'esm-cjs': {'FORMATS': 'esm,cjs'},
    'cjs': {'FORMATS': 'cjs'}, 'umd': {'FORMATS': 'umd'},
    'tiny-triple': tiny, 'tiny-esm': {**tiny, 'FORMATS': 'esm'},
    'no-min': {'MINIFY': '0'}, 'no-map': {'NO_MAP': '1'},
    'no-min-no-map': {'MINIFY': '0', 'NO_MAP': '1'},
}
ram = tempfile.TemporaryDirectory(dir='/dev/shm') if Path('/dev/shm').is_dir() else None
if ram:
    cases['tmpfs'] = {'BENCH_OUT': ram.name + '/out'}
Path('tiny.ts').write_text('export const value = 1;\n')
results = []
outputs = {}
def build(tool, name, traced):
    env = {**os.environ, 'DTS': '0', 'MINIFY': '1', 'FORMATS': 'esm,cjs,umd', **cases[name]}
    if traced:
        env['TRACE'] = '1'
    out = Path(env.get('BENCH_OUT', 'out'))
    if out.exists():
        shutil.rmtree(out)
    cmd = ['node', 'node_modules/.bin/' + tool] + (['build'] if tool == 'rslib' else [])
    start = time.perf_counter()
    p = subprocess.run(cmd, env=env, capture_output=True, text=True)
    ms = (time.perf_counter() - start) * 1000
    if p.returncode or 'error   ' in (p.stdout + p.stderr).lower():
        raise RuntimeError(p.stdout + p.stderr)
    marks = [json.loads(s[6:]) for s in p.stderr.splitlines() if s.startswith('TRACE ')]
    if name == 'triple' and tool not in outputs:
        check = subprocess.check_output(['node', '--experimental-vm-modules', 'validate.mjs', str(out), tool])
        data = json.loads(check)
        assert not data['dts'] and len(data['outputs']) == 3
        assert all(len(item['exports']) == 20 for item in data['outputs'].values())
        outputs[tool] = data
    return {'tool': tool, 'case': name, 'ms': ms, 'marks': marks}

for traced, rounds in [(False, 11), (True, 7)]:
    pairs = [(t,c) for t in tools for c in (['triple','esm','tiny-triple'] if traced else cases)]
    for i in range(rounds + 1):
        random.Random(78 + i).shuffle(pairs)
        for t,c in pairs:
            row = build(t,c,traced)
            if i:
                results.append({**row, 'round':i, 'traced':traced})
        print('trace',traced,'round',i,flush=True)
    for t,c in sorted(pairs):
        values = [r['ms'] for r in results if (r['tool'],r['case'],r['traced']) == (t,c,traced)]
        print(t,c,'median',round(statistics.median(values),1),flush=True)
exports = [item['exports'] for o in outputs.values() for item in o['outputs'].values()]
assert all(x == exports[0] for x in exports)
Path('js-build.json').write_text(json.dumps({'outputs':outputs,'results':results}))
