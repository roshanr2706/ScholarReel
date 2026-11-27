import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import { FETCH_BLOCKED_PORTS, listenFetchable } from './testkit.js'

test('the blocked list matches what fetch refuses', async () => {
  for (const port of [1, 6000, 6665, 10080]) {
    assert.ok(FETCH_BLOCKED_PORTS.has(port))
    await assert.rejects(fetch(`http://127.0.0.1:${port}/`), /fetch failed/)
  }
})

test('a server that lands on a port fetch refuses moves to another one', async () => {
  const tries = [6000, 0]
  const server = await listenFetchable(createServer((_req, res) => res.end('ok')), () => tries.shift() ?? 0)
  try {
    const { port } = server.address() as AddressInfo
    assert.ok(!FETCH_BLOCKED_PORTS.has(port))
    assert.equal(await (await fetch(`http://127.0.0.1:${port}/`)).text(), 'ok')
  } finally { await new Promise(r => server.close(r)) }
})
