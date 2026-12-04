import { build } from 'esbuild'
import { mkdir, copyFile } from 'node:fs/promises'
import { boardOptions } from './scripts/board-options.mjs'
await mkdir('dist',{recursive:true})
await build({...boardOptions,minify:true})
for(const file of ['index.html','board.css']) await copyFile(file,'dist/'+file)
