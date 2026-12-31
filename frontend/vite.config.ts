import { cpSync, existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// pdf.js loads these at run time: decoders for scanned pages, and character maps and fonts for PDFs that don't embed them
for (const dir of ['wasm', 'cmaps', 'standard_fonts']) {
  cpSync(`node_modules/pdfjs-dist/${dir}`, `public/pdfjs/${dir}`, { recursive: true })
}

// The licences ask that their texts come with the app
const line = '='.repeat(78)
const lock = JSON.parse(readFileSync('package-lock.json', 'utf8')).packages as Record<string, { dev?: boolean; optional?: boolean; version?: string; license?: string }>
const folders = Object.keys(lock).filter((k) => k && !lock[k].dev && !lock[k].optional && existsSync(k))
const texts = (folder: string) => readdirSync(folder).filter((f) => /^(licen[cs]e|copying|notice)/i.test(f)).map((f) => readFileSync(`${folder}/${f}`, 'utf8').trim())
const entry = (name: string, licence: string, found: string[]) => `${line}\n${name}\nLicence: ${licence}\n${line}\n\n${found.join('\n\n')}\n`
writeFileSync('public/licences-web.txt', [
  ...folders.map((k) => entry(`${k.replace('node_modules/', '')} ${lock[k].version}`, lock[k].license ?? 'see below', texts(k))),
  ...['wasm', 'cmaps', 'standard_fonts'].map((d) => entry(`pdf.js: ${d}`, 'see below', texts(`public/pdfjs/${d}`))),
  readFileSync('src/galaxy/art/CREDITS.txt', 'utf8').replace(/^/, `${line}\n`),
].join('\n'))

export default defineConfig({
  plugins: [react()],
  build: { outDir: '../meta_engine/web/static', emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  server: { fs: { allow: ['..'] }, proxy: { '/api': 'http://127.0.0.1:8600' } },
})
