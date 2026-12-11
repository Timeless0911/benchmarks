"""Build a 1,000-file binary re-export tree and calibrate emitted UTF-8 sizes."""
import os
from pathlib import Path
import subprocess
import shutil

src=Path('src')
def path(i):
    return src/'index.ts' if i==0 else src/f'group{(i-1)//50:02}/item{i-1:03}.ts'
paths=[path(i) for i in range(1000)]
def write_sources(padding):
    for i,file in enumerate(paths):
        lines=['/** '+('x'*padding[i])+' */']
        if i:
            n=i-1
            lines.extend([f'export interface Item{n} {{ id: number; label: string }}',
                          f'export const item{n}: Item{n} = {{ id: {n}, label: "item{n}" }};'])
        for child in (2*i+1,2*i+2):
            if child>=len(paths): continue
            spec=os.path.relpath(paths[child].with_suffix(''),file.parent)
            if not spec.startswith('.'):spec='./'+spec
            lines.append(f'export * from "{spec}";')
        file.write_text('\n'.join(lines)+'\n')
def build():
    subprocess.run(['node','node_modules/@rslib/core/bin/rslib.js','build'],check=True,stdout=subprocess.DEVNULL)
def sizes():
    return [(Path('dist')/f.relative_to(src)).with_suffix('.d.ts').stat().st_size for f in paths]

write_sources([1]*len(paths))
build()
initial=sizes()
assert max(initial)<1000
shutil.copytree(src, "src-compact")
write_sources([1+1000-b for b in initial])
build()
final=sizes()
assert set(final)=={1000},[(str(f),b) for f,b in zip(paths,final) if b!=1000][:10]
print('Verified 1000 declarations, exactly 1000 bytes each.')
