import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import cfg from './rslib.config.mjs';

const hash = input => createHash('sha256').update(input).digest('hex');
function ordered(value) {
  if (Array.isArray(value)) return value.map(ordered);
  if (value && Object.getPrototypeOf(value) === Object.prototype)
    return Object.fromEntries(Object.keys(value).sort().map(key => [key,ordered(value[key])]));
  return value;
}
cfg.plugins = [{
  name: 'compare-transforms',
  setup(api) {
    api.modifyRspackConfig((config,{environment}) => {
      const modules = {};
      config.plugins.push({apply(compiler) {
        compiler.hooks.compilation.tap('compare-transforms', compilation => {
          compilation.hooks.succeedModule.tap('compare-transforms', module => {
            if (!module.resource) return;
            const name = path.relative(process.cwd(),module.resource);
            const source = module.originalSource();
            if (!source) return;
            const text = source.source();
            const map = source.map();
            modules[name] = {code:hash(text),map:map?hash(JSON.stringify(ordered(map))):null,bytes:Buffer.byteLength(text),
              loaders:module.loaders?.map(l=>l.loader)};
          });
        });
        compiler.hooks.done.tap('compare-transforms',()=>fs.writeFileSync('module-'+environment.name+'.json',JSON.stringify(modules)));
      }});
    });
  }
}];
export default cfg;
