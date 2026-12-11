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
try {
 for(let i=-2;i<20;i++){
  for(const method of i%2===0?['sync','async4']:['async4','sync']){
   fs.rmSync(dir,{force:true,recursive:true});
   const start=performance.now();
   if(method==='sync')sync(files);else await writeOutputFiles(files);
   const ms=performance.now()-start;
   for(const [p,txt] of files)if(fs.readFileSync(p,'utf8')!==txt)throw Error(p);
   if(i>=0)rows.push({pair:i+1,method,ms});
  }
 }
}finally{fs.rmSync(temp,{force:true,recursive:true});}
const median=xs=>{const ys=[...xs].sort((a,b)=>a-b);return (ys[9]+ys[10])/2;};
const values=method=>rows.filter(r=>r.method===method).map(r=>r.ms);
const s=values('sync'),a=values('async4');
const summary={node:process.version,sync:median(s),async4:median(a),asyncFaster:s.filter((v,i)=>v>a[i]).length};
fs.writeFileSync(new URL('results-'+process.version+'.json',import.meta.url),JSON.stringify({summary,rows},null,2));
console.log(summary);
