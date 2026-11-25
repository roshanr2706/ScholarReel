/** Reads notes from .md / .txt / .pdf files in the browser. PDF support loads on first use. */

export const NOTES_LIMIT = 50000 // matches the API's rawNotes limit
const PDF_MAX_BYTES = 40 * 1024 * 1024
const PDF_MAX_PAGES = 300

export interface NotesResult {
  text: string
  /** Friendly note shown under the notes box, e.g. "Read 12 pages". */
  note: string
}

export const NOTES_ACCEPT = '.md,.txt,.pdf,text/plain,text/markdown,application/pdf'

export async function readNotesFile(file: File): Promise<NotesResult> {
  const isPdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name)
  if (!isPdf) {
    if (!/\.(md|markdown|txt)$/i.test(file.name) && !file.type.startsWith('text/')) {
      throw new Error('Choose a PDF, .md or .txt file.')
    }
    return clip(await file.text(), `Loaded ${file.name}`)
  }
  if (file.size > PDF_MAX_BYTES) throw new Error('That PDF is over 40 MB. Try exporting just the pages you need.')

  const pdfjs = await import('pdfjs-dist')
  const workerUrl = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
  pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

  const task = pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) })
  let doc
  try {
    doc = await task.promise
  } catch (err) {
    const name = (err as { name?: string })?.name
    throw new Error(name === 'PasswordException'
      ? 'This PDF is password-protected. Remove the password and try again.'
      : 'This PDF could not be opened. It may be damaged.')
  }

  const pages = Math.min(doc.numPages, PDF_MAX_PAGES)
  const parts: string[] = []
  for (let n = 1; n <= pages; n++) {
    const page = await doc.getPage(n)
    const content = await page.getTextContent()
    let line = ''
    const lines: string[] = []
    for (const item of content.items) {
      if (!('str' in item)) continue
      line += item.str
      if (item.hasEOL) { lines.push(line); line = '' }
      else if (item.str && !line.endsWith(' ')) line += ' '
    }
    if (line.trim()) lines.push(line)
    const text = lines.map(l => l.replace(/\s+/g, ' ').trim()).filter(Boolean).join('\n')
    if (text) parts.push(text)
    page.cleanup()
  }
  const total = doc.numPages
  await task.destroy()

  const text = parts.join('\n\n')
  if (text.replace(/\s/g, '').length < 40) {
    throw new Error('This PDF has no readable text. It might be scanned images; try a PDF with selectable text, or paste your notes.')
  }
  const skipped = total > pages ? ` (first ${pages} of ${total} pages)` : ''
  return clip(text, `Read ${pages} page${pages === 1 ? '' : 's'} from ${file.name}${skipped}`)
}

function clip(text: string, note: string): NotesResult {
  if (text.length <= NOTES_LIMIT) return { text, note }
  return { text: text.slice(0, NOTES_LIMIT), note: `${note}. It was long, so only the first ${NOTES_LIMIT.toLocaleString()} characters were kept.` }
}
