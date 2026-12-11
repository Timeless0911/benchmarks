import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {writeOutputFiles} from './writers.mjs';

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'dts-fd-sample-'));
const files = new Map();
for (let i = 0; i < 1000; i++) {
  const group = String(Math.floor(i / 50)).padStart(2, '0');
  const item = String(i).padStart(3, '0');
  const dest = i === 999 ? 'index.d.ts' : `group${group}/item${item}.d.ts`;
  const content = `export interface Item${i} { id: number; label: string }\nexport declare const item${i}: Item${i};`;
  files.set(path.join(temp, 'dist', dest), content.padEnd(99, ' ') + '\n');
}
async function asyncAll() {
  const directories = new Map();
  await Promise.all(Array.from(files, async ([file, content]) => {
    const dir = path.dirname(file);
    if (!directories.has(dir)) directories.set(dir, fs.promises.mkdir(dir, {recursive: true}));
    await directories.get(dir);
    await fs.promises.writeFile(file, content);
  }));
}
const observations = [];
try {
  for (const method of ['async4', 'asyncAll', 'asyncAll', 'async4']) {
    fs.rmSync(path.join(temp, 'dist'), {recursive: true, force: true});
    const baseline = fs.readdirSync('/proc/self/fd').length;
    let peak = baseline;
    const sampler = setInterval(() => {
      peak = Math.max(peak, fs.readdirSync('/proc/self/fd').length);
    }, 1);
    try {
      if (method === 'async4') await writeOutputFiles(files);
      else await asyncAll();
    } finally {
      clearInterval(sampler);
    }
    observations.push({method, baseline, sampledExtraFds: peak - baseline});
  }
} finally {
  fs.rmSync(temp, {recursive: true, force: true});
}
console.log('FD_RESULTS', JSON.stringify({observations}));
fs.writeFileSync('fd-results.json', JSON.stringify(observations));
