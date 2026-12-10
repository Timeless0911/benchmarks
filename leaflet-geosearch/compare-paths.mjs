// Controlled ablations for the exact package versions pinned in package-lock.json.
import Module, {registerHooks} from 'node:module';
const mode = process.env.PATH_CASE || '';
const tracing = process.env.PATH_TRACE === '1';
globalThis.pathMark = (name, data) => {
  if (tracing) process.stderr.write('PATH ' + JSON.stringify({name, pid:process.pid, time:performance.timeOrigin+performance.now(), data})+'\n');
};
globalThis.pathMark('boot',performance.timeOrigin);
if (tracing) {
  const original = Module._extensions['.js'];
  Module._extensions['.js'] = function(module, filename) {
    if (!filename.endsWith('/typescript/lib/typescript.js')) return original.apply(this,arguments);
    globalThis.pathMark('ts-load-start');
    try { return original.apply(this,arguments); } finally { globalThis.pathMark('ts-load-end'); }
  };
}
registerHooks({
  load(url,ctx,next) {
    const result=next(url,ctx);
    if(!/\/(rsbuild-plugin-dts\/dist\/(index|tsc|e)\.js|rolldown-plugin-dts\/dist\/tsc-[^/]+\.mjs)$/.test(url) || result.source==null) return result;
    let src=Buffer.from(result.source).toString();
    function replace(from,to) {
      if(!src.includes(from)) throw Error('Missing probe: '+from);
      src=src.replace(from,to);
    }
    if(url.endsWith('rsbuild-plugin-dts/dist/index.js')) {
      if(mode.includes('inproc')) {
        const start=src.indexOf('const jsExtension = extname(import.meta.filename);');
        const end=src.indexOf('            });\n            api.onAfterBuild',start);
        if(start<0||end<0) throw Error('Missing child block');
        src=src.slice(0,start)+`dtsPromise = import('./dts.js').then(m=>m.generateDts(dtsGenOptions)).then(()=>({status:'success'}));\n`+src.slice(end);
      } else if(tracing) replace('const childProcess = fork(', "globalThis.pathMark('fork'); const childProcess = fork(");
    }
    if(url.endsWith('rsbuild-plugin-dts/dist/e.js') && tracing) {
      replace('async function generateDts(data) {', "async function generateDts(data) {globalThis.pathMark('dts-handler');");
    }
    if(url.endsWith('rsbuild-plugin-dts/dist/tsc.js')) {
      const a='const preEmitDiagnostics = ts.getPreEmitDiagnostics(program);';
      const b='const emitResult = program.emit();\n            const allDiagnostics';
      if(tracing) replace('const program = ts.createProgram({', "globalThis.pathMark('program-start'); const program = ts.createProgram({");
      replace(a, (tracing?"globalThis.pathMark('program-ready',[program.getRootFileNames().length,program.getSourceFiles().length]); ":'')+
        (mode.includes('fast')?'const preEmitDiagnostics = [];':a));
      replace(b,(tracing?"globalThis.pathMark('diagnostics-done'); ":'')+
        (mode.includes('fast')?'const emitResult = program.emit(undefined,undefined,undefined,true,undefined,true);':'const emitResult = program.emit();')+
        (tracing?"globalThis.pathMark('emit-done'); ":'')+'\n            const allDiagnostics');
    }
    if(url.includes('rolldown-plugin-dts') && src.includes('function tscEmitCompiler(tscOptions)')) {
      const a='const program = languageContext.getCreateProgram(ts)({';
      if(tracing) replace(a,"globalThis.pathMark('program-start'); "+a);
      const b='const sourceFile = program.getSourceFile(id);\n\tif (!sourceFile)';
      replace(b,(tracing?"globalThis.pathMark('program-ready',[program.getRootFileNames().length,program.getSourceFiles().length]); ":'')+
        (mode.includes('full')?"const errors=ts.getPreEmitDiagnostics(program); if(errors.length) throw Error(ts.flattenDiagnosticMessageText(errors[0].messageText,' ')); ":'')+
        (tracing?"globalThis.pathMark('diagnostics-done'); ":'')+b);
      if(tracing) replace('const { emitSkipped, diagnostics } = program.emit(file,',"globalThis.pathMark('file-emit',file.fileName); const { emitSkipped, diagnostics } = program.emit(file,");
    }
    return {...result,source:src};
  }
});
