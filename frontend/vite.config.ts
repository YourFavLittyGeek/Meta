import { cpSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// pdf.js loads these at run time: decoders for scanned pages, and character maps and fonts for PDFs that don't embed them
for (const dir of ['wasm', 'cmaps', 'standard_fonts']) {
  cpSync(`node_modules/pdfjs-dist/${dir}`, `public/pdfjs/${dir}`, { recursive: true })
}

export default defineConfig({
  plugins: [react()],
  build: { outDir: '../meta_engine/web/static', emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  server: { proxy: { '/api': 'http://127.0.0.1:8600' } },
})
