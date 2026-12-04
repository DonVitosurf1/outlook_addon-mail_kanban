// Leistungsmessung der Board-Logik: npm run bench. Bündelt scripts/bench-cases.ts wie scripts/test.mjs die Tests.
import { build } from 'esbuild'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const directory = await mkdtemp(join(tmpdir(), 'mail-board-bench-'))
try {
  const outfile = join(directory, 'bench.mjs')
  await build({ entryPoints: ['scripts/bench-cases.ts'], bundle: true, platform: 'node', format: 'esm', outfile })
  const { runBench } = await import(pathToFileURL(outfile).href)
  console.log(runBench([5000, 20000], 30))
} finally { await rm(directory, { recursive: true, force: true }) }
