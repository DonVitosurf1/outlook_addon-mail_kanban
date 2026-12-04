
import { context } from 'esbuild'
import { createServer } from 'node:http'
import { readFile, copyFile, mkdir } from 'node:fs/promises'
import { watchFile } from 'node:fs'
import { extname, join } from 'node:path'
const root = process.cwd()
await mkdir('dist',{recursive:true})
const ctx = await context({entryPoints:['src/board.ts'],bundle:true,sourcemap:true,outfile:'dist/board.js',target:'es2022'})
await ctx.watch()
for (const f of ['index.html','board.css']) { await copyFile(f,'dist/'+f); watchFile(f,{interval:500},()=>copyFile(f,'dist/'+f)) }
const types={'.html':'text/html;charset=utf-8','.js':'text/javascript','.css':'text/css','.map':'application/json'}
createServer(async (q,r)=>{
  const p=q.url.split('?')[0]; const f=join(root,'dist',p==='/'?'index.html':p)
  try{const b=await readFile(f);r.writeHead(200,{'content-type':types[extname(f)]||'application/octet-stream','cache-control':'no-store'});r.end(b)}
  catch{r.writeHead(404);r.end('nicht gefunden')}
}).listen(5173,'127.0.0.1',()=>console.log('http://127.0.0.1:5173'))
