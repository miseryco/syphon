import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { existsSync, readFileSync } from 'node:fs'
import { basename, dirname } from 'node:path'
import { defineConfig, loadEnv } from 'vite'

const shared = new URL('./shared/', import.meta.url)

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const base = env.VITE_BASE_PATH || '/syphon/'
  const feed = new URL('./public/appcast.xml', import.meta.url)
  return {
    appType: 'mpa',
    base,
    plugins: [{
      name: 'syphon-shared-html',
      transformIndexHtml: {
        order: 'pre',
        handler(html, { filename }) {
          if (filename.endsWith('/download/index.html')) {
            const destination = existsSync(feed)
              ? execFileSync('python3', [fileURLToPath(new URL('./scripts/appcast_download.py', import.meta.url)),
                fileURLToPath(feed)], { encoding: 'utf8' }).trim()
              : env.VITE_DOWNLOAD_URL?.trim()
            if (destination) {
              const url = new URL(destination, new URL(base, 'https://site.invalid'))
              if (!['https:', 'http:'].includes(url.protocol)) throw new Error('Invalid Mac download URL')
              const link = url.origin === 'https://site.invalid' ? url.pathname + url.search + url.hash : url.href
              const href = link.replaceAll('&', '&amp;').replaceAll('"', '&quot;')
              html = html.replace(/<p data-mac-download>.*?<\/p>/, () =>
                `<p>To use Syphon, you’ll need the license key from your Polar purchase email.</p>
                 <p data-mac-download><a href="${href}">Download Syphon for Mac</a></p>
                 <p>Open the disk image, drag Syphon into Applications, then launch Syphon and enter your key.</p>`)
            }
          }
          const pageLink = `href="%BASE_URL%${basename(dirname(filename))}/"`
          return html.replace(/<!-- include ([\w-]+) -->/g, (_, name) => {
            const partial = readFileSync(new URL(name + '.html', shared), 'utf8')
            return name === 'footer'
              ? partial.replace(pageLink, `${pageLink} aria-current="page"`)
              : partial
          })
        },
      },
      handleHotUpdate({ file, server }) {
        if (file.includes('/shared/') && file.endsWith('.html')) {
          server.ws.send({ type: 'full-reload' })
          return []
        }
      },
    }],
    build: { rollupOptions: { input: ['index.html', 'download/index.html', 'support/index.html', 'privacy/index.html'] } },
  }
})
