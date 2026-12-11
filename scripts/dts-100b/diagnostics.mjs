import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { sync, serialAsync, writeOutputFiles } from './writers.mjs';

const methods = { sync, async1: serialAsync, async4: writeOutputFiles };
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'dts-write-trace-'));
const dist = path.join(root, 'dist');
const files = new Map();
for (let i = 0; i < 1000; i++) {
  const group = String(Math.floor(i / 50)).padStart(2, '0');
  const item = String(i).padStart(3, '0');
  const relative = i === 999 ? 'index.d.ts' : `group${group}/item${item}.d.ts`;
  const declaration = `export interface Item${i} { id: number; label: string }\nexport declare const item${i}: Item${i};`;
  files.set(path.join(dist, relative), declaration.padEnd(99, ' ') + '\n');
}
try {
  const traceMethod = process.argv[2];
  if (traceMethod) {
    await methods[traceMethod](files);
  } else {
    const order = ['async1', 'async4', 'sync'];
    const rows = [];
    for (let i = 0; i < 24; i++) {
      const shift = i % 3;
      const sequence = [...order.slice(shift), ...order.slice(0, shift)];
      if (Math.floor(i / 3) % 2) sequence.reverse();
      for (const method of sequence) {
        fs.rmSync(dist, { recursive: true, force: true });
        const start = performance.now();
        await methods[method](files);
        const ms = performance.now() - start;
        if (i >= 6) rows.push({ round: i - 5, method, ms });
        for (const [file, expected] of files) {
          if (fs.readFileSync(file, 'utf8') !== expected) throw Error(file);
        }
      }
    }
    fs.writeFileSync('diagnostics.json', JSON.stringify(rows));
    const medians = Object.fromEntries(order.map(method => {
      const times = rows.filter(r => r.method === method).map(r => r.ms).sort((a,b) => a-b);
      return [method, (times[8] + times[9]) / 2];
    }));
    console.log('DIAGNOSTIC_MEDIANS', JSON.stringify(medians));
  }
} finally {
  fs.rmSync(root, { recursive: true, force: true });
}
