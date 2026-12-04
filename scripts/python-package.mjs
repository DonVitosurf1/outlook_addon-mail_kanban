import {readFile, readdir, mkdir, writeFile} from 'node:fs/promises'
import {zipSync} from 'fflate'

export async function pythonFiles(){
  const modules=await readdir('python-board/outlook_kanban')
  const paths=['Mail-Board.cmd','Mail-Board-mit-Server.cmd','python-board/browser_board.py',
    'python-board/host.js','python-board/README.md','dist/index.html','dist/board.js','dist/board.css',
    ...modules.filter(name=>name.endsWith('.py')||name==='ai_prompts.json').map(name=>'python-board/outlook_kanban/'+name)]
  return Object.fromEntries(await Promise.all(paths.map(async path=>[path,new Uint8Array(await readFile(path))])))
}

if(process.argv.includes('--zip')){
  await mkdir('downloads',{recursive:true})
  const path='downloads/Mail-Board-Python.zip'
  await writeFile(path,zipSync(await pythonFiles(),{level:6}))
  console.log(path)
}
