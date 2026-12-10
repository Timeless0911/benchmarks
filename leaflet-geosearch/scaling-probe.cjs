const fs = require('node:fs'), m = require('node:module'), cp = require('node:child_process');
const log = (event, extra = {}) => fs.appendFileSync(process.env.LIFETIME_LOG, JSON.stringify({event, ms:Number(process.hrtime.bigint())/1e6, pid:process.pid, ...extra})+'\n');
const child = typeof process.send === 'function';
if (!child) {
 const fork=cp.fork;
 cp.fork=function(file,...args) {
   const c=fork.call(this,file,...args);
   if (/rsbuild-plugin-dts\/dist\/dts\.js$/.test(file)) {
    log('fork',{worker:c.pid,cache:m.getCompileCacheDir()??null});
    c.on('exit',(code,signal)=>log('child-exit',{worker:c.pid, code,signal}));
   }
   return c;
 };
 m.syncBuiltinESMExports();
} else {
 const send=process.send;
 process.send=function(message,...args) {
   if(message==='success')log('dts-success');
   return send.call(this,message,...args);
 };
}
if (child) {
 const spawn=cp.spawn;
 cp.spawn=function(file,args,...rest) {
   const c=spawn.call(this,file,args,...rest);
   if(args.includes('--emitDeclarationOnly'))
     log('native-dts',{file,args,nativePid:c.pid,cache:m.getCompileCacheDir()??null});
   return c;
 };
 m.syncBuiltinESMExports();
}
