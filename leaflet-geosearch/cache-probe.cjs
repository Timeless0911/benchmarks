// Untimed preflight only. Record the cache when a process actually loads TS.
const mod = require('node:module')
const load = mod._extensions['.js']
mod._extensions['.js'] = function (module, file) {
  if (file.endsWith('/typescript/lib/typescript.js')) {
    console.error('CACHE ' + JSON.stringify({
      worker: typeof process.send === 'function',
      dir: mod.getCompileCacheDir() ?? null,
    }))
  }
  return load.apply(this, arguments)
}
