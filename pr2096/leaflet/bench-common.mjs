export const formats = (process.env.FORMATS || 'esm,cjs,umd').split(',');
export const dts = process.env.DTS === '1';
export const trace = (name) => {
  if (process.env.TRACE) process.stderr.write('TRACE ' + JSON.stringify([name, performance.now()]) + '\n');
};
export const minify = process.env.MINIFY !== '0';
