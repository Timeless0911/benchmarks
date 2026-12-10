"""Run from leaflet-geosearch after the workflow installs its pinned inputs."""
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import tempfile
import time

cli = Path('node_modules/@rslib/core/bin/rslib.js')
plugin = Path('node_modules/rsbuild-plugin-dts/dist/index.js')
stock = {p: p.read_bytes() for p in (cli, plugin)}
subprocess.run(['patch', '-p1', '-i', 'rslib-1.0.3-dts-cache.patch'], check=True)
patch = {p: p.read_bytes() for p in stock}
rounds = int(os.getenv('ROUNDS', '8'))
rows, probes, hashes = [], [], {}
env = os.environ.copy()
for k in ('NODE_OPTIONS', 'NODE_COMPILE_CACHE', 'RSLIB_DTS_CACHE_DIR',
          'NODE_DISABLE_COMPILE_CACHE', 'TRACE', 'NODE_V8_COVERAGE'):
    env.pop(k, None)

def run(tool, count, mode, tmp, variant, probe=False):
    for p, data in (patch if variant == 'patch' else stock).items():
        p.write_bytes(data)
    e = dict(env, CI='true' if mode == 'default CI' else 'false',
             TMPDIR=str(tmp), FORMATS='esm,cjs,umd', MINIFY='1', DTS='1', DTS_COUNT=str(count))
    if probe:
        e['NODE_OPTIONS'] = '--require=' + str(Path('cache-probe.cjs').resolve())
    shutil.rmtree('out', ignore_errors=True)
    args = ['node', 'node_modules/.bin/' + tool] + (['build'] if tool == 'rslib' else [])
    t = time.perf_counter_ns()
    proc = subprocess.run(args, env=e, capture_output=True, text=True, timeout=90)
    ms = (time.perf_counter_ns()-t)/1e6
    if proc.returncode:
        raise RuntimeError(proc.stdout + proc.stderr)
    got = {str(p.relative_to('out')): hashlib.sha256(p.read_bytes()).hexdigest()
           for p in Path('out').rglob('*') if p.is_file()}
    assert got and got == hashes.setdefault((tool, count), got)
    if tool == 'rslib':
        assert sum(p.endswith('.d.ts') for p in got) == 26 * count
    if probe:
        events = [json.loads(s[6:]) for s in proc.stderr.splitlines() if s.startswith('CACHE ')]
        workers = [v for v in events if v['worker']]
        main = [v for v in events if not v['worker']]
        assert len(main) == 1 and len(workers) == count, events
        active = mode != 'default CI'
        assert bool(main[0]['dir']) == active, events
        assert all(v['dir'] == (main[0]['dir'] if variant=='patch' else None) for v in workers), events
        probes.append(dict(mode=mode, count=count, variant=variant, events=events))
    return round(ms, 3)

try:
    for i in range(-1, rounds):
        cases = [(mode,n) for mode in ('default CI','cold/warm') for n in (1,2)]
        random.Random(724+i).shuffle(cases)
        for mode,n in cases:
            variants = ['stock','patch']
            if n == 1 and mode == 'default CI':
                variants.append('tsdown')
            off = (i+n) % len(variants)
            variants = variants[off:] + variants[:off]
            with tempfile.TemporaryDirectory() as root:
                for v in variants:
                    tmp = Path(root)/v
                    tmp.mkdir()
                    tool = 'tsdown' if v == 'tsdown' else 'rslib'
                    for state in (('cold','warm') if mode=='cold/warm' else (mode,)):
                        ms = run(tool,n,state,tmp,v,probe=(i==-1 and tool=='rslib'))
                        if i>=0:
                            rows.append(dict(round=i, dts=n, mode=state, variant=v, ms=ms))
        print('finished round',i,flush=True)
finally:
    for path,data in stock.items():
        path.write_bytes(data)

def median(n, mode, v):
    return statistics.median(r['ms'] for r in rows if (r['dts'],r['mode'],r['variant'])==(n,mode,v))

lines=['CLI wall time in milliseconds, median of '+str(rounds)+' runs.',
       '', '| DTS workers | Mode | Rslib stock | Rslib patch | Patch − stock | tsdown |',
       '|---:|---|---:|---:|---:|---:|']
for n in (1,2):
    for mode in ('default CI','cold','warm'):
        a,b=median(n,mode,'stock'),median(n,mode,'patch')
        ts=f"{median(n,mode,'tsdown'):.1f}" if (n,mode)==(1,'default CI') else '—'
        lines.append(f'| {n} | {mode} | {a:.1f} | {b:.1f} | {b-a:+.1f} | {ts} |')
summary='\n'.join(lines)+'\n'
print(summary)
Path('cache-summary.md').write_text(summary)
if os.getenv('GITHUB_STEP_SUMMARY'):
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f: f.write(summary)
Path('cache-results.json').write_text(json.dumps(dict(runs=rows, probes=probes,
    output_sha256={f'{t}-{n}':h for (t,n),h in hashes.items()}),indent=2)+'\n')
