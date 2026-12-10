import fs from 'node:fs';
import vm from 'node:vm';
import zlib from 'node:zlib';
import path from 'node:path';
const dir=process.argv[2],tool=process.argv[3];
const ctx=vm.createContext({console,URL});
vm.runInContext('globalThis.window = globalThis.self = globalThis; globalThis.L = {}',ctx);
const jsFiles=fs.readdirSync(dir,{recursive:true}).filter(p=>/\.(js|mjs|cjs)$/.test(p));
const outputs={};
for(const file of jsFiles){
 const source=fs.readFileSync(path.join(dir,file),'utf8');
 let names;
 if(file.startsWith('umd/')){
  vm.runInContext(source,ctx);names=Object.keys(ctx.GeoSearch);
 }else if(file.startsWith('cjs/')){
  const mod={exports:{}}; vm.runInContext('(function(require,module,exports,__filename){'+source+'\n})',ctx)(s=>{if(s==='leaflet') return ctx.L;if(s==='url') return {URL};throw Error(s)},mod,mod.exports,'bench.js');
  names=Object.keys(mod.exports);
 }else{
  const esm=new vm.SourceTextModule(source,{context:ctx});await esm.link(s=>{if(s!=='leaflet')throw Error(s);return new vm.SyntheticModule(['default','Control','Icon','DomUtil','DomEvent','Marker','FeatureGroup','latLngBounds','marker','featureGroup','divIcon','latLng'],function(){this.setExport('default',ctx.L)},{context:ctx})});await esm.evaluate();names=Object.keys(esm.namespace);
 }
 outputs[file]={exports:names.filter(n=>n!=='__esModule').sort(),gzip:zlib.gzipSync(source).length};
}
const dts=fs.readdirSync(dir,{recursive:true}).filter(p=>/\.d\.(?:m|c)?ts$/.test(p));
console.log(JSON.stringify({tool,outputs,dts},null,2));
