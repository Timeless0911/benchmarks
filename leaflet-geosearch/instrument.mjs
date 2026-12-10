import { registerHooks } from 'node:module';
registerHooks({
  load(url, ctx, next) {
    const res = next(url,ctx);
    let s = res.source;
    if (s == null) return res;
    if (!/\/rsbuild-plugin-dts\/dist\/tsc\.js$|\/rolldown-plugin-dts\/dist\/tsc-[^/]+\.mjs$/.test(url)) return res;
    s = typeof s === 'string' ? s : Buffer.from(s).toString();
    function pre(token,code) {
      if (!s.includes(token)) throw new Error('marker missing: '+token);
      s=s.replace(token,code+token);
    }
    const end=n=>'record("'+n+'",performance.now()-last); last=performance.now();\n';
    if (url.includes('rsbuild-plugin-dts')) {
      pre('const program = ts.createProgram({','let last=performance.now();\n');
      pre('const preEmitDiagnostics = ts.getPreEmitDiagnostics(program);',end('rs.createProgram'));
      pre('const emitResult = program.emit();\n            const allDiagnostics',end('rs.diagnostics'));
      pre('const allDiagnostics = preEmitDiagnostics',end('rs.emit'));
      if (process.env.OMIT_DIAGNOSTICS==='1') s=s.replace('ts.getPreEmitDiagnostics(program);','[];');
      pre('await processDtsFiles(bundle, cwd, declarationDir, dtsExtension, redirect, configPath','let last=performance.now();\n');
      pre('if (diagnosticMessages.length)',end('rs.rewrite'));
    } else {
      if (!s.includes('function tscEmitCompiler(tscOptions)')) return res;
      pre('const { program, file } = createOrGetTsModule(tscOptions);','let last=performance.now();\n');
      pre('let dtsCode;',end('ts.programLookup'));
      pre('if (emitSkipped && diagnostics.length)',end('ts.emitFile'));
    }
    return {...res,source:s+'\nfunction record(k,v){process.stderr.write("DETAIL "+JSON.stringify([k,v])+"\\n");}\n'};
  }
});
