import { formats, dts, minify, trace } from './bench-common.mjs';
trace('config-eval');
export default {
  source: { entry: { geosearch:'./src/index.ts' }, tsconfigPath:(process.env.TSCONFIG || './tsconfig.types.json') },
  lib: formats.map((format,i)=>({
    format, syntax:'es2016', umdName:'GeoSearch',
    dts: dts && i===0,
    output:{ distPath:{root:'out/'+format},externals:format==='umd'?{leaflet:{root:'L',amd:'leaflet',commonjs:'leaflet',commonjs2:'leaflet'}}:['leaflet'] },
  })),
  performance:{buildCache:false,printFileSize:false},
  output:{ target:'web',minify, sourceMap:{js:'source-map'},autoExternal:false },
  plugins: process.env.TRACE ? [{name:'trace',setup(api){
    trace('setup');
    api.onBeforeCreateCompiler(()=>{trace('beforeCompiler')});
    api.onAfterCreateCompiler(()=>{trace('afterCompiler')});
    api.onBeforeBuild(()=>{trace('beforeBuild')});
    api.onAfterBuild(()=>{trace('afterBuild')});
    api.modifyRspackConfig((config,{environment})=>{
      config.plugins.push({apply(c){
        const mark=n=>()=>{trace(environment.name+':'+n)};
        for(const n of ['beforeRun','compile','afterCompile','emit','afterEmit','done']) c.hooks[n].tap('trace',mark(n));
      }});
    });
  }}] : [],
};
