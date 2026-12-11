import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { sync } from './writers.mjs';
import { writeWithLimit } from './bounded-write.mjs';

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'rslib-writer-100b-'));
const dist = path.join(root, 'dist');
const files = new Map();
for (let i = 0; i < 1000; i++) {
  const item = String(i).padStart(3, '0');
  const group = String(Math.floor(i / 50)).padStart(2, '0');
  const relative = i === 999 ? 'index.d.ts' : `group${group}/item${item}.d.ts`;
  const text = `export interface Item${i} { id: number; label: string }\nexport declare const item${i}: Item${i};`.padEnd(99, ' ') + '\n';
  if (Buffer.byteLength(text) !== 100) throw Error('Unexpected file size');
  files.set(path.join(dist, relative), text);
}
async function writeAll() {
  const dirs = new Map();
  await Promise.all(Array.from(files, async ([file, content]) => {
    const dir = path.dirname(file);
    if (!dirs.has(dir)) dirs.set(dir, fs.promises.mkdir(dir, {recursive:true}));
    await dirs.get(dir);
    await fs.promises.writeFile(file, content);
  }));
}
const methods = ['sync', 4, 8, 16, 32, 64, 'all'];
const rows = [];
async function run(method, round, position) {
  fs.rmSync(dist, {recursive: true, force: true});
  const start = performance.now();
  if (method === 'sync') sync(files);
  else if (method === 'all') await writeAll();
  else await writeWithLimit(files, method);
  const ms = performance.now() - start;
  for (const [file, text] of files) {
    if (fs.readFileSync(file, 'utf8') !== text) throw Error(file);
  }
  if (round > 0) rows.push({round, position, method, ms});
}
try {
  for (const m of methods) await run(m, 0, 0);
  for (const m of methods.toReversed()) await run(m, 0, 0);
  for (let r = 0; r < 28; r++) {
    const offset = (Math.floor(r / 2) + Number(process.env.REPLICA || 0)) % 7;
    const order = [0, 1, 6, 2, 5, 3, 4].map(i => methods[(i + offset) % 7]);
    if (r % 2) order.reverse();
    for (const [i, method] of order.entries()) await run(method, r + 1, i + 1);
  }
} finally {
  fs.rmSync(root, {recursive:true, force:true});
}
const summary = Object.fromEntries(methods.map(m => {
  const times = rows.filter(row => row.method === m).map(row => row.ms).sort((a,b) => a-b);
  return [m, (times[13] + times[14]) / 2];
}));
fs.writeFileSync('limit-results.json', JSON.stringify({node:process.version,summary,rows}));
console.log('LIMIT_RESULTS', JSON.stringify({summary,rows}));
