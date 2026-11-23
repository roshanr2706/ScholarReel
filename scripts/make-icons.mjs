// Generates the PWA icons into public/icons with no dependencies.
// Run: node scripts/make-icons.mjs
import { deflateSync } from 'node:zlib'
import { mkdirSync, writeFileSync } from 'node:fs'

const BG = [8, 11, 16]
const ACCENT = [56, 189, 248]
const TRACK = [28, 38, 51]

// Play triangle above a part-filled progress bar, inside the maskable safe zone.
function sample(u, v) {
  const inTriangle = u >= 0.4 && u <= 0.66 && Math.abs(v - 0.44) <= 0.17 * (1 - (u - 0.4) / 0.26)
  if (inTriangle) return ACCENT
  if (v >= 0.7 && v <= 0.735 && u >= 0.26 && u <= 0.74) return u <= 0.56 ? ACCENT : TRACK
  return BG
}

function crc32(buf) {
  let crc = ~0
  for (const byte of buf) {
    let c = (crc ^ byte) & 0xff
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    crc = (crc >>> 8) ^ c
  }
  return ~crc >>> 0
}

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type), data])
  const len = Buffer.alloc(4)
  len.writeUInt32BE(data.length)
  const crc = Buffer.alloc(4)
  crc.writeUInt32BE(crc32(body))
  return Buffer.concat([len, body, crc])
}

function png(size) {
  const SS = 3 // supersampling for smooth edges
  const stride = size * 3 + 1
  const raw = Buffer.alloc(stride * size)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const sum = [0, 0, 0]
      for (let sy = 0; sy < SS; sy++) {
        for (let sx = 0; sx < SS; sx++) {
          const c = sample((x + (sx + 0.5) / SS) / size, (y + (sy + 0.5) / SS) / size)
          sum[0] += c[0]
          sum[1] += c[1]
          sum[2] += c[2]
        }
      }
      const o = y * stride + 1 + x * 3
      raw[o] = sum[0] / (SS * SS)
      raw[o + 1] = sum[1] / (SS * SS)
      raw[o + 2] = sum[2] / (SS * SS)
    }
  }
  const ihdr = Buffer.alloc(13)
  ihdr.writeUInt32BE(size, 0)
  ihdr.writeUInt32BE(size, 4)
  ihdr.set([8, 2, 0, 0, 0], 8) // 8-bit RGB
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ])
}

mkdirSync('public/icons', { recursive: true })
for (const size of [180, 192, 512]) {
  writeFileSync(`public/icons/icon-${size}.png`, png(size))
  console.log(`public/icons/icon-${size}.png`)
}
