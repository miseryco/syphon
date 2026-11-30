const destination = import.meta.env.VITE_DOWNLOAD_URL?.trim()
if (destination) {
  const siteRoot = new URL(import.meta.env.BASE_URL, location.origin)
  const link = document.createElement('a')
  link.href = new URL(destination, siteRoot).href
  link.textContent = 'Get Syphon for Mac'
  document.querySelector('[data-mac-download]').replaceChildren(link)
}
