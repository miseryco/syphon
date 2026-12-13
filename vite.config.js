import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { existsSync, readFileSync } from 'node:fs'
import { basename, dirname, relative, sep } from 'node:path'
import { defineConfig, loadEnv } from 'vite'
import { formatGroups } from './export-formats/catalogue.js'

const shared = new URL('./shared/', import.meta.url)
const root = fileURLToPath(new URL('./', import.meta.url))
const publicSite = 'https://misery.co/syphon/'
const guidePath = format => `export-formats/${format.slug}/`
const guides = new Map(formatGroups.flatMap(group =>
  group.formats.map(format => [guidePath(format) + 'index.html', format])))
const sitePages = [
  'index.html', 'changelog/index.html', 'compatibility/index.html', 'guides/index.html',
  'community-presets/index.html', 'support/index.html', 'privacy/index.html', ...guides.keys(),
]

function escapeHtml(text) {
  return text.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

function formatDirectory() {
  return formatGroups.map(group => {
    const links = group.formats.map(format =>
      `<li><a href="%BASE_URL%${guidePath(format)}">${escapeHtml(format.title)}</a></li>`).join('\n')
    return `<section><h2>${escapeHtml(group.name)}</h2><ul>${links}</ul></section>`
  }).join('\n')
}

function guidePage(format, steps) {
  const shell = readFileSync(new URL('export-guide.html', shared), 'utf8')
  const fields = { ...format, canonical: publicSite + guidePath(format) }
  const breadcrumbs = {
    '@context': 'https://schema.org', '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Syphon', item: publicSite },
      { '@type': 'ListItem', position: 2, name: 'Export guides', item: publicSite + 'guides/' },
      { '@type': 'ListItem', position: 3, name: format.title, item: fields.canonical },
    ],
  }
  const setup = format.shownByDefault ? '' :
    `<p class="format-setup">In <strong>Settings → Files → Show in Format menu</strong>, turn on <strong>${escapeHtml(format.name)}</strong> before your first export.</p>`
  return shell.replace(/{{(title|description|canonical)}}/g, (_, field) => escapeHtml(fields[field]))
    .replace('{{breadcrumbs}}', () => JSON.stringify(breadcrumbs).replaceAll('<', '\\u003c'))
    .replace('<!-- format setup -->', () => setup)
    .replace('<!-- guide steps -->', () => steps)
}

// Link previews repeat the title, description and canonical URL that each page declares.
function shareCard(page, html) {
  const patterns = {
    title: /<title>\s*([^<]+?)\s*<\/title>/,
    description: /<meta\s+name="description"\s+content="([^"]+)"/,
    canonical: /<link\s+rel="canonical"\s+href="([^"]+)"/,
  }
  return readFileSync(new URL('share-card.html', shared), 'utf8').replace(/{{(\w+)}}/g, (_, field) => {
    const value = html.match(patterns[field])?.[1]
    if (!value) throw new Error(`${page} needs a ${field} for its share card`)
    return value.replaceAll('"', '&quot;')
  })
}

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
          const page = relative(root, filename).split(sep).join('/')
          const guide = guides.get(page)
          if (guide) html = guidePage(guide, html)
          if (sitePages.includes(page)) html = html.replace('</head>', () => shareCard(page, html) + '</head>')
          html = html.replace('<!-- format directory -->', formatDirectory)
          if (html.includes('data-mac-download')) {
            const destination = existsSync(feed)
              ? execFileSync('python3', [fileURLToPath(new URL('./scripts/appcast_download.py', import.meta.url)),
                fileURLToPath(feed)], { encoding: 'utf8' }).trim()
              : env.VITE_DOWNLOAD_URL?.trim()
            if (destination) {
              const url = new URL(destination, new URL(base, 'https://site.invalid'))
              if (!['https:', 'http:'].includes(url.protocol)) throw new Error('Invalid Mac download URL')
              const link = url.origin === 'https://site.invalid' ? url.pathname + url.search + url.hash : url.href
              const href = link.replaceAll('&', '&amp;').replaceAll('"', '&quot;')
              html = html.replace(/data-mac-download href="[^"]*"/, () => `data-mac-download href="${href}"`)
            }
          }
          const pageLink = `href="%BASE_URL%${basename(dirname(filename))}/"`
          return html.replace(/<!-- include ([\w-]+) -->/g, (_, name) => {
            const partial = readFileSync(new URL(name + '.html', shared), 'utf8')
            return name === 'footer'
              ? partial.replace(pageLink, `${pageLink} aria-current="page"`)
              : partial
          }).replaceAll('{{formatCount}}', String(guides.size))
        },
      },
      handleHotUpdate({ file, server }) {
        if (file.includes('/shared/') && file.endsWith('.html')) {
          server.ws.send({ type: 'full-reload' })
          return []
        }
      },
      generateBundle() {
        const urls = sitePages.map(page =>
          `  <url><loc>${publicSite}${page.replace(/index\.html$/, '')}</loc></url>`)
        this.emitFile({
          type: 'asset', fileName: 'sitemap.xml',
          source: `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`,
        })
      },
    }],
    build: { rollupOptions: { input: [...sitePages, 'download/index.html'] } },
  }
})
