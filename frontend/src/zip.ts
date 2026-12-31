/** Reads a ZIP file in the browser, so that a folder of PDFs can be given at once. Nothing is sent anywhere to open it. */

const MOST_FILES = 2000
const MOST_BYTES = 2_000_000_000
const KEEP = /\.(pdf|xlsx|xlsm|xls|csv|tsv|ris|txt|nbib|bib|xml|enw|docx|md)$/i

const u16 = (v: DataView, at: number) => v.getUint16(at, true)
const u32 = (v: DataView, at: number) => v.getUint32(at, true)

/** The files in a ZIP that Murph can use: PDFs and the files it reads. Folders inside are flattened. */
export async function unzip(zip: Blob): Promise<File[]> {
  // The directory at the end says where each file starts
  const tail = Math.min(zip.size, 65_557)
  const end = new DataView(await zip.slice(zip.size - tail).arrayBuffer())
  let at = -1
  for (let i = end.byteLength - 22; i >= 0; i--) if (u32(end, i) === 0x06054b50) { at = i; break }
  if (at < 0) throw new Error('This is not a ZIP file that Murph can open.')
  const count = u16(end, at + 10), size = u32(end, at + 12), start = u32(end, at + 16)
  if (count === 0xffff || start === 0xffffffff) throw new Error('This ZIP file is too large to open here. Unzip it and add the files.')
  if (count > MOST_FILES) throw new Error(`This ZIP file holds more than ${MOST_FILES.toLocaleString()} files. Add them in parts.`)
  const dir = new DataView(await zip.slice(start, start + size).arrayBuffer())
  const names = new TextDecoder()
  const found: File[] = []
  let total = 0
  for (let i = 0, p = 0; i < count && p + 46 <= dir.byteLength; i++) {
    if (u32(dir, p) !== 0x02014b50) throw new Error('This ZIP file is damaged.')
    const flags = u16(dir, p + 8), method = u16(dir, p + 10), packed = u32(dir, p + 20), unpacked = u32(dir, p + 24)
    const n = u16(dir, p + 28), extra = u16(dir, p + 30), note = u16(dir, p + 32), local = u32(dir, p + 42)
    const path = names.decode(new Uint8Array(dir.buffer, dir.byteOffset + p + 46, n))
    p += 46 + n + extra + note
    const name = path.split(/[\\/]/).pop() ?? ''
    if (!name || path.endsWith('/') || /(^|\/)__MACOSX\//.test(path) || name.startsWith('.') || !KEEP.test(name)) continue
    if (flags & 1) throw new Error(`${name} in the ZIP file has a password. Unzip it yourself and add the files.`)
    if (method !== 0 && method !== 8) throw new Error(`${name} is packed in a way that Murph cannot open. Unzip it and add the files.`)
    total += unpacked
    if (total > MOST_BYTES) throw new Error('This ZIP file is too large to open here. Unzip it and add the files.')
    const head = new DataView(await zip.slice(local, local + 30).arrayBuffer())
    if (u32(head, 0) !== 0x04034b50) throw new Error('This ZIP file is damaged.')
    const from = local + 30 + u16(head, 26) + u16(head, 28)
    const packedPart = zip.slice(from, from + packed)
    const body = method === 0 ? packedPart : await inflate(packedPart, unpacked, name)
    found.push(new File([body], name, { type: /\.pdf$/i.test(name) ? 'application/pdf' : '' }))
  }
  return found
}

/** Unpacks one file, and stops as soon as it gives more than it said it holds, so that a small ZIP cannot fill the memory. */
async function inflate(packed: Blob, said: number, name: string): Promise<Blob> {
  const reader = packed.stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader()
  const parts: Uint8Array[] = []
  let got = 0
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    got += value.byteLength
    if (got > said) {
      await reader.cancel()
      throw new Error(`${name} in the ZIP file is larger than it says. Unzip it yourself and add the files.`)
    }
    parts.push(value)
  }
  return new Blob(parts as BlobPart[])
}

export const isZip = (f: File) => /\.zip$/i.test(f.name)

/** The files given, with every ZIP replaced by what is in it. */
export async function expand(files: File[]): Promise<File[]> {
  if (!files.some(isZip)) return files
  const all: File[] = []
  for (const f of files) all.push(...(isZip(f) ? await unzip(f) : [f]))
  if (!all.length) throw new Error('The ZIP file holds no PDFs or files that Murph can read.')
  return all
}
