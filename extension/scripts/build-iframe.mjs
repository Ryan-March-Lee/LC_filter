import { build } from 'esbuild';

await build({
  entryPoints: ['iframe/app.js'],
  bundle: true,
  format: 'iife',
  target: 'es2020',
  minify: false,
  sourcemap: false,
  outfile: 'iframe/bundle.js',
  logLevel: 'info',
});
