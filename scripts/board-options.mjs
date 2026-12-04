import { readFile } from 'node:fs/promises'
/** Gemeinsame esbuild-Einstellungen für build.mjs und scripts/preview.mjs: Version aus package.json, Markdown als Text. */
const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'))
export const boardOptions = { entryPoints: ['src/board.ts'], bundle: true, outfile: 'dist/board.js', target: 'es2022',
  define: { __APP_VERSION__: JSON.stringify(pkg.version) }, loader: { '.md': 'text' } }
