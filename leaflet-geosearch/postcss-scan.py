import importlib.util
from pathlib import Path
import json, os, random, shutil, statistics, subprocess, time
spec=importlib.util.spec_from_file_location('opt','optimize-js.py')
opt=importlib.util.module_from_spec(spec)
spec.loader.exec_module(opt)
b=opt.original[opt.build]
old='''                        for (let searchPlace of searchPlaces){
                            let filepath = path.join(dir, searchPlace);'''
new='''                        let names;
                        try { names = new Set(await fs.promises.readdir(dir)); } catch {}
                        for (let searchPlace of searchPlaces){
                            if (names && !searchPlace.includes('/') && !names.has(searchPlace)) continue;
                            let filepath = path.join(dir, searchPlace);'''
assert b.count(old)==1
def configure(case):
    opt.build.write_text(b.replace(old,new) if case=='directory' else b)
opt.variant=configure
rows=[]
_,canonical,_=opt.run('baseline')
for i in range(37):
    order=['baseline','directory']
    random.Random(i+437).shuffle(order)
    row={}
    for c in order:
        ms,blobs,_=opt.run(c)
        assert blobs==canonical
        row[c]=ms
    if i:rows.append(row)
opt.build.write_text(b)
Path('postcss-ab.json').write_text(json.dumps(rows))
print('paired median saving',statistics.median(r['baseline']-r['directory'] for r in rows))
