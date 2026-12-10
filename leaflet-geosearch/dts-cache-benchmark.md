# Leaflet GeoSearch DTS compile cache benchmark

Run the Leaflet workflow on Node 24.22.1. It installs the original lockfile, then alternates the published Rslib 1.0.3 and a two-file patch to those same installed packages. The patch forwards the CLI's default Node compile-cache directory only to forked DTS workers. It respects the caller's NODE_COMPILE_CACHE and retains the existing CI guard. There is no Rslib package release or change to Rolldown.

All builds use ESM, CJS and UMD, minification and source maps. DTS is enabled on ESM, or on both ESM and CJS. The tsdown reference uses the base branch's three-format build with declarations enabled.

- Default CI uses CI=true. This is a negative control. The new automatic cache forwarding should be inactive.
- Cold and warm run on the same CI runner with CI=false for the build subprocess only, to exercise Rslib's local default behavior. No NODE_COMPILE_CACHE is set. Every cold build gets an empty private TMPDIR, and the next warm build reuses only that variant's directory. No cross-job cache is restored. Cold refers to the Node compile cache, not the OS page cache.
- Eight timed rounds follow an untimed preflight. Preflight records the actual Node compile-cache directory at TS load for the CLI and each DTS worker. Each timed run deletes build outputs, starts a fresh CLI, measures elapsed time through exit and checks all output hashes outside the timer. The patch and stock Rslib must emit identical bytes. The summary reports medians; cache-results.json contains all samples.

To reproduce, follow the workflow's input download and npm install steps, then run `python3 -u bench-dts-cache.py` in this directory. Use ROUNDS=1 for a smoke test.
