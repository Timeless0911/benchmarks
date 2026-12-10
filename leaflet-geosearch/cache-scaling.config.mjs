import base from './rslib.config.mjs';
// Keep all eight JS builds identical across measurements; only vary DTS count.
export default {
  ...base,
  lib: Array.from({length: 8}, (_, i) => ({
    ...base.lib[0],
    id: 'lib' + i,
    dts: i < Number(process.env.DTS_COUNT),
    output: {...base.lib[0].output, distPath: {root: 'out/lib' + i}},
  })),
};
