import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'

const root = resolve(import.meta.dirname, '..')

/** Every file under src/ that the server's code imports, directly or through another src/ file. */
function srcImports(): string[] {
  const found = new Set<string>()
  const queue = readdirSync(join(root, 'server')).filter(f => f.endsWith('.ts') && !f.endsWith('.test.ts') && f !== 'testkit.ts')
    .map(f => join(root, 'server', f))
  const seen = new Set(queue)
  while (queue.length) {
    const file = queue.pop()!
    for (const [, spec] of readFileSync(file, 'utf8').matchAll(/from '(\.[^']+)'/g)) {
      // "./engine.js" and "../types" both name a .ts file; .json and other files aren't code to follow.
      const bare = resolve(dirname(file), spec).replace(/\.js$/, '')
      if (/\.\w+$/.test(bare) && !bare.endsWith('.ts')) continue
      const target = bare.endsWith('.ts') ? bare : `${bare}.ts`
      const path = relative(root, target).replaceAll('\\', '/')
      if (!path.startsWith('src/') || seen.has(target)) continue
      seen.add(target)
      found.add(path)
      queue.push(target)
    }
  }
  return [...found].sort()
}

test('the server image copies every src/ file the server imports', () => {
  // The runtime stage copies src/ files one by one; a missing one stops the server from starting (2026-12-09).
  const dockerfile = readFileSync(join(root, 'Dockerfile'), 'utf8')
  const missing = srcImports().filter(path => !dockerfile.includes(`COPY ${path} ./${path}`))
  assert.deepEqual(missing, [])
})
