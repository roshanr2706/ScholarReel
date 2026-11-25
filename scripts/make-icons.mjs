// Generates the PWA icons into public/icons with no dependencies.
// Run: node scripts/make-icons.mjs
import { deflateSync } from 'node:zlib'
import { mkdirSync, writeFileSync } from 'node:fs'

const LILAC = [139, 124, 246]
const CREAM = [255, 248, 240]
const LINE = [239, 230, 218]
const INK = [46, 42, 71]
const PEACH = [255, 190, 172]
const BUTTER = [245, 184, 61]

const inRoundRect = (u, v, x0, y0, x1, y1, r) => {
  if (u < x0 || u > x1 || v < y0 || v > y1) return false
  const cx = Math.min(Math.max(u, x0 + r), x1 - r)
  const cy = Math.min(Math.max(v, y0 + r), y1 - r)
  return (u - cx) ** 2 + (v - cy) ** 2 <= r * r
}
const dist = (u, v, x, y) => Math.hypot(u - x, v - y)

// The scroll-buddy mascot: a cream page with a face on lilac, sparkle top right.
// `pad` shrinks the art toward the centre (used for the maskable icon's safe zone).
function sample(u0, v0, pad = 1) {
  const u = 0.5 + (u0 - 0.5) / pad
  const v = 0.5 + (v0 - 0.5) / pad
  // sparkle (4-point star)
  const su = u - 0.76, sv = v - 0.2
  if (Math.abs(su) ** 0.6 + Math.abs(sv) ** 0.6 <= 0.13 ** 0.6) return BUTTER
  if (!inRoundRect(u, v, 0.26, 0.22, 0.74, 0.8, 0.11)) return LILAC
  if (inRoundRect(u, v, 0.37, 0.3, 0.63, 0.335, 0.017)) return LINE
  if (dist(u, v, 0.415, 0.5) <= 0.036 || dist(u, v, 0.585, 0.5) <= 0.036) return INK
  if (dist(u, v, 0.35, 0.585) <= 0.04 || dist(u, v, 0.65, 0.585) <= 0.04) return PEACH
  // smile: lower half of a ring
  const d = dist(u, v, 0.5, 0.575)
  if (v > 0.585 && d >= 0.05 && d <= 0.078) return INK
  return CREAM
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

function png(size, pad = 1) {
  const SS = 3 // supersampling for smooth edges
  const stride = size * 3 + 1
  const raw = Buffer.alloc(stride * size)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const sum = [0, 0, 0]
      for (let sy = 0; sy < SS; sy++) {
        for (let sx = 0; sx < SS; sx++) {
          const c = sample((x + (sx + 0.5) / SS) / size, (y + (sy + 0.5) / SS) / size, pad)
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
writeFileSync('public/icons/icon-maskable-512.png', png(512, 0.82))
console.log('public/icons/icon-maskable-512.png')
