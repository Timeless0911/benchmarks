from pathlib import Path as P
import json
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
