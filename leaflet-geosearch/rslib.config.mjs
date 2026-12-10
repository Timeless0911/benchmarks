import { formats, dts, minify, trace } from './bench-common.mjs';
trace('config-eval');
export default {
  source: { entry: { geosearch:(process.env.BENCH_ENTRY || './src/index.ts') }, tsconfigPath:(process.env.TSCONFIG || './tsconfig.types.json') },
  lib: formats.map((format,i)=>({
    format, syntax:'es2016', umdName:'GeoSearch',
    dts: dts && i < Number(process.env.DTS_COUNT || 1),
    output:{ distPath:{root:(process.env.BENCH_OUT || 'out')+'/'+format},externals:format==='umd'?{leaflet:{root:'L',amd:'leaflet',commonjs:'leaflet',commonjs2:'leaflet'}}:['leaflet'] },
  })),
  performance:{buildCache:false,printFileSize:false},
  output:{ target:'web',minify, sourceMap:{js:process.env.NO_MAP ? false : 'source-map'},autoExternal:false },
  plugins: process.env.TRACE ? [{name:'trace',setup(api){
    trace('setup');
    api.modifyBundlerChain((_,{environment})=>{trace(environment.name+':chain')});
    api.onBeforeCreateCompiler(()=>{trace('beforeCompiler')});
    api.onAfterCreateCompiler(()=>{trace('afterCompiler')});
    api.onBeforeBuild(()=>{trace('beforeBuild')});
    api.onAfterBuild(()=>{trace('afterBuild')});
    api.modifyRspackConfig((config,{environment})=>{
      trace(environment.name+':config');
      config.plugins.push({apply(c){
        const mark=n=>()=>{trace(environment.name+':'+n)};
        c.hooks.thisCompilation.tap('trace',compilation=>{
          for(const n of ['finishModules','seal','afterSeal'])
            compilation.hooks[n].tap('trace',mark(n));
          for(const stage of [-10000,10000])
            compilation.hooks.processAssets.tap({name:'trace',stage},mark('assets'+stage));
        });
        for(const n of ['beforeRun','compile','afterCompile','emit','afterEmit','done']) c.hooks[n].tap('trace',mark(n));
      }});
    });
  }}] : [],
};
