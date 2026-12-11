import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {performance} from 'node:perf_hooks';
import {sync, writeOutputFiles} from './writers.mjs';
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'rslib-writer-100b-'));
const dir=path.join(temp,'dist');
const files=new Map();
for(let i=0;i<1000;i++){
  const relative=i===999?'index.d.ts':path.join('group'+String(Math.floor(i/50)).padStart(2,'0'),'item'+String(i).padStart(3,'0')+'.d.ts');
  const txt=('export interface Item'+i+' { id: number; label: string }\nexport declare const item'+i+': Item'+i+';').padEnd(99,' ')+'\n';
  if(Buffer.byteLength(txt)!==100)throw Error('Unexpected size');
  files.set(path.join(dir,relative),txt);
}
const rows=[];
const methods = {
  sync,
  async4: writeOutputFiles,
  async syncInAll(files) {
    const dirs = new Set();
    await Promise.all(Array.from(files, ([file, content]) => {
      const parent = path.dirname(file);
      if (!dirs.has(parent)) {
        fs.mkdirSync(parent, {recursive: true});
        dirs.add(parent);
      }
      return fs.writeFileSync(file, content);
    }));
  },
  async asyncAll(files) {
    const dirs = new Map();
    await Promise.all(Array.from(files, async ([file, content]) => {
      const parent = path.dirname(file);
      if (!dirs.has(parent)) dirs.set(parent, fs.promises.mkdir(parent, {recursive:true}));
      await dirs.get(parent);
      await fs.promises.writeFile(file, content);
    }));
  }
};
const labels=['sync','syncInAll','async4','asyncAll'];
try {
 for(let i=-2;i<20;i++){
  const offset=(i+4)%4;
  const order=[...labels.slice(offset),...labels.slice(0,offset)];
  if(Math.floor(i/4)%2)order.reverse();
  for(const method of order){
  fs.rmSync(dir,{force:true,recursive:true});
   const start=performance.now();
   await methods[method](files);
   const ms=performance.now()-start;
   for(const [p,txt] of files)if(fs.readFileSync(p,'utf8')!==txt)throw Error(p);
   if(i>=0)rows.push({pair:i+1,method,ms});
  }
 }
}finally{fs.rmSync(temp,{force:true,recursive:true});}
const median=xs=>{const ys=[...xs].sort((a,b)=>a-b);return (ys[9]+ys[10])/2;};
const values=method=>rows.filter(r=>r.method===method).map(r=>r.ms);
const summary=Object.fromEntries(labels.map(key=>[key,median(values(key))]));
fs.writeFileSync(new URL('results.json',import.meta.url),JSON.stringify({node:process.version,summary,rows},null,2));
console.log(summary);
