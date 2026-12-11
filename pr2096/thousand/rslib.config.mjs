export default {
  lib: [{ format: 'esm', dts: true, syntax: 'es2022' }],
  source: { entry: { index: './src/index.ts' }, tsconfigPath: './tsconfig.json' },
  output: { distPath: { root: 'dist' } },
  performance: { buildCache: false, printFileSize: false },
};
