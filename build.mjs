import { build } from 'esbuild'
import { mkdir, copyFile, readFile } from 'node:fs/promises'
const pkg=JSON.parse(await readFile('package.json','utf8'))
await mkdir('dist',{recursive:true})
await build({entryPoints:['src/board.ts'],bundle:true,minify:true,outfile:'dist/board.js',target:'es2022',
  define:{__APP_VERSION__:JSON.stringify(pkg.version)},loader:{'.md':'text'}})
for(const file of ['index.html','board.css']) await copyFile(file,'dist/'+file)
