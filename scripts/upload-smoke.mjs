// Disposable-container integration check: import a prepared MP4 with generation disabled.
import assert from 'node:assert/strict'
import { readFile, writeFile } from 'node:fs/promises'
const base = 'http://127.0.0.1:3000'
const mode = process.argv[2] || 'create'
async function json(path, options) {
  const response = await fetch(base + path, options)
  assert.ok(response.ok, `${response.status}: ${await response.clone().text()}`)
  return response.status === 204 ? undefined : response.json()
}
async function upload(contents, title) {
  const form = new FormData()
  for (const [key, value] of Object.entries({ courseCode: 'CPSC 213', title, series: 'Upload smoke test', episode: '2', total: '3' })) form.append(key, value)
  form.append('video', new Blob([contents], { type: 'video/mp4' }), 'prepared.mp4')
  const job = await json('/api/videos/upload', { method: 'POST', body: form })
  assert.equal(job.kind, 'upload')
  const deadline = Date.now() + 120000
  let next
  do {
    next = await json(`/api/jobs/${job.id}`)
    if (['draft', 'failed'].includes(next.state)) return next
    await new Promise(resolve => setTimeout(resolve, 500))
  } while (Date.now() < deadline)
  throw new Error('Import timed out')
}
assert.equal((await json('/api/state')).generationEnabled, false)
if (mode === 'persist') {
  const ids = JSON.parse(await readFile('/data/upload-smoke-ids.json', 'utf8'))
  for (const id of ids) {
    const video = await json(`/api/videos/${id}`)
    assert.equal(video.origin, 'upload')
    assert.equal(video.status, 'draft')
    const range = await fetch(base + video.mediaUrl, { headers: { Range: 'bytes=0-99' } })
    assert.equal(range.status, 206)
    assert.equal((await range.arrayBuffer()).byteLength, 100)
    await json(`/api/videos/${id}/publish`, { method: 'POST' })
    assert.ok((await json('/api/feed?scope=all')).some(v => v.id === id))
    await json(`/api/videos/${id}`, { method: 'DELETE' })
  }
  console.log('PASS: uploaded drafts and media survived replacement; publish, range playback and deletion work')
} else {
  const ids = []
  for (const path of process.argv.slice(3)) {
    const job = await upload(await readFile(path), `Prepared upload: ${path.split('/').pop()}`)
    assert.equal(job.state, 'draft', job.error)
    const video = await json(`/api/videos/${job.videoId}`)
    assert.equal(video.origin, 'upload')
    assert.equal(video.episode, 2)
    assert.equal(video.total, 3)
    assert.ok(video.durationSec > 0)
    assert.deepEqual(video.beats, [])
    assert.equal(video.sourceUrl, undefined)
    assert.ok(!(await json('/api/feed?scope=all')).some(v => v.id === video.id))
    assert.equal((await fetch(base + `/api/videos/${video.id}/source`)).status, 404)
    assert.equal((await fetch(base + `/api/videos/${video.id}/regenerate`, { method: 'POST' })).status, 409)
    ids.push(video.id)
    console.log(`PASS: imported ${path}; video=${video.id}; duration=${video.durationSec}`)
  }
  const invalid = await upload(Buffer.from('This is not a video'), 'Invalid upload check')
  assert.equal(invalid.state, 'failed')
  assert.equal(invalid.videoId, undefined)
  await json(`/api/jobs/${invalid.id}`, { method: 'DELETE' })
  await writeFile('/data/upload-smoke-ids.json', JSON.stringify(ids))
  console.log('PASS: invalid MP4 contents failed without creating a video')
}
