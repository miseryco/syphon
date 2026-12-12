import waterlineFrames from './cover-waterline.json'

const canvas = document.querySelector('[data-cover-pool]')
const pour = document.querySelector('[data-pour-loop]')

if (canvas && pour && 'IntersectionObserver' in window && 'ResizeObserver' in window) {
  mountCover(canvas, pour)
}

// Each station delays and attenuates the impact height sampled in Blender.
// Heights use 1/4096 of the sprite width, independent of display size.
function expandWaterline({ left, right, stations }, last) {
  function heightAt(launch, frame, station) {
    const [delay, gain, offset] = stations[station]
    const position = frame - delay
    const start = Math.floor(position)
    const fraction = position - start
    const index = (start % launch.length + launch.length) % launch.length
    const next = (index + 1) % launch.length
    const height = offset + gain * (launch[index] + fraction * (launch[next] - launch[index]))
    // Ease the outer quarter of each side to the flat CSS waterline.
    const t = Math.min(1, (last - station) / (last * 0.25))
    return height * t * t * (3 - 2 * t)
  }

  return right.map((_, frame) => Float32Array.from({ length: last * 2 + 1 }, (_, index) => {
    const station = index - last
    return heightAt(station < 0 ? left : right, frame, Math.abs(station))
  }))
}

function createPool(canvas) {
  const context = canvas.getContext('2d')
  if (!context) return null
  let curves, width, height, waterline, sampleSpacing, sampleHeight

  function resize(cssWidth, cssHeight, waterlineTop, streamBoxWidth, color) {
    width = cssWidth
    height = cssHeight
    waterline = waterlineTop
    sampleSpacing = waterlineFrames.step * streamBoxWidth
    sampleHeight = streamBoxWidth / 4096
    // A few flat pixels on each end give the curve room to meet the page.
    const available = Math.max(1, Math.floor((width / 2 - 6) / sampleSpacing))
    const last = Math.min(available, waterlineFrames.stations.length - 1)
    if (curves?.[0].length !== 2 * last + 1) curves = expandWaterline(waterlineFrames, last)
    context.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0)
    context.fillStyle = color
  }

  function draw(index) {
    const curve = curves[index]
    const last = curve.length - 1
    const leftEdge = (width - last * sampleSpacing) / 2
    context.clearRect(0, 0, width, height)
    context.beginPath()
    context.moveTo(0, waterline)
    context.lineTo(leftEdge, waterline)
    // Pass through every station and use horizontal tangents at the flat edges.
    for (let sample = 0; sample < last; sample++) {
      const x = leftEdge + sample * sampleSpacing
      const current = curve[sample]
      const next = curve[sample + 1]
      const startTangent = sample === 0 ? 0 : (next - curve[sample - 1]) / 6
      const endTangent = sample + 1 === last ? 0 : (curve[sample + 2] - current) / 6
      context.bezierCurveTo(
        x + sampleSpacing / 3, waterline - (current + startTangent) * sampleHeight,
        x + sampleSpacing * 2 / 3, waterline - (next - endTangent) * sampleHeight,
        x + sampleSpacing, waterline - next * sampleHeight,
      )
    }
    context.lineTo(width, waterline)
    context.lineTo(width, height)
    context.lineTo(0, height)
    context.closePath()
    context.fill()
  }

  return { resize, draw }
}

function resizeCanvas(canvas, bounds, resolution) {
  const width = Math.max(1, Math.round(bounds.width * resolution))
  const height = Math.max(1, Math.round(bounds.height * resolution))
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
}

// One clock drives the Blender pour and the pool, so a ripple leaves the impact
// as each crown in the rendered stream spreads.
function mountCover(canvas, pour) {
  const rig = canvas.parentElement
  const pourBox = pour.parentElement
  const poster = pourBox.querySelector('img')
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)')
  const sourceHeight = Number(poster.getAttribute('height'))
  const fps = Number(pour.dataset.fps)
  const frameCount = Number(pour.dataset.frames)
  const columns = Number(pour.dataset.columns)
  const rows = Math.ceil(frameCount / columns)
  const pourContext = pour.getContext('2d')
  const pool = createPool(canvas)
  if (!pool || !pourContext) return
  let frames
  let loading = false
  let visible = false
  let needsLayout = true
  let frame = null
  let still = null
  let previousFrame = null
  let elapsed = 0
  let shownFrame = -1

  function updateLayout() {
    const bounds = canvas.getBoundingClientRect()
    if (!bounds.width || !bounds.height) return false

    const pourBounds = pour.getBoundingClientRect()
    const waterline = rig.getBoundingClientRect().bottom - bounds.top
    const color = getComputedStyle(rig).getPropertyValue('--amber').trim()
    const resolution = window.devicePixelRatio
    resizeCanvas(canvas, bounds, resolution)
    resizeCanvas(pour, pourBounds, resolution)
    pool.resize(
      bounds.width,
      bounds.height,
      waterline,
      pourBounds.width,
      color,
    )
    needsLayout = false
    return true
  }

  function drawPour(index) {
    const { width, height } = pour
    const sourceWidth = frames.naturalWidth / columns
    const pitch = frames.naturalHeight / rows
    const gutter = (pitch - sourceHeight) / 2
    pourContext.clearRect(0, 0, width, height)
    pourContext.drawImage(
      frames,
      (index % columns) * sourceWidth, Math.floor(index / columns) * pitch + gutter, sourceWidth, sourceHeight,
      0, 0, width, height,
    )
    pourBox.setAttribute('data-playing', '')
  }

  function render() {
    const index = Math.round(elapsed * fps) % frameCount
    if (!needsLayout && index === shownFrame) return
    if (needsLayout && !updateLayout()) return
    // Open the depression beneath the jet only once the artwork can cover it.
    if (!(frames && !reducedMotion.matches) && !poster.naturalWidth) return
    pool.draw(index)
    canvas.setAttribute('data-pool-ready', '')
    if (frames && !reducedMotion.matches) drawPour(index)
    shownFrame = index
  }

  function animate(now) {
    frame = requestAnimationFrame(animate)
    const delta = previousFrame === null ? 0 : now - previousFrame
    previousFrame = now
    elapsed += delta / 1000
    render()
  }

  // Reduce Motion and the moments before the loop loads show the first frame of both.
  function renderStill() {
    if (still !== null) return
    still = requestAnimationFrame(() => {
      still = null
      if (visible && !document.hidden) render()
    })
  }

  function loadFrames() {
    loading = true
    const image = new Image()
    image.decoding = 'async'
    image.fetchPriority = 'low'
    image.src = pour.dataset.src
    image.decode().then(() => {
      frames = image
      shownFrame = -1
      updatePlayback()
    }, () => {})
  }

  function updatePlayback() {
    const motion = !reducedMotion.matches
    const canPlay = visible && !document.hidden && motion
    if (canPlay && !loading) loadFrames()

    if (canPlay && frames) {
      if (frame !== null) return
      if (still !== null) cancelAnimationFrame(still)
      still = null
      needsLayout = true
      frame = requestAnimationFrame(animate)
      return
    }

    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
    previousFrame = null
    if (!motion) {
      elapsed = 0
      shownFrame = -1
      pourBox.removeAttribute('data-playing')
    }
    if (visible && !document.hidden) {
      needsLayout = true
      renderStill()
    }
  }

  const intersection = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    updatePlayback()
  })
  intersection.observe(rig.closest('.opening'))

  function invalidateLayout() {
    needsLayout = true
    if (frame === null && visible && !document.hidden) renderStill()
  }

  function watchResolution() {
    const resolution = matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`)
    resolution.addEventListener('change', () => {
      invalidateLayout()
      watchResolution()
    }, { once: true })
  }

  poster.addEventListener('load', invalidateLayout, { once: true })
  const resize = new ResizeObserver(invalidateLayout)
  resize.observe(canvas)
  resize.observe(pour)
  resize.observe(rig)
  window.addEventListener('resize', invalidateLayout)
  watchResolution()
  reducedMotion.addEventListener('change', updatePlayback)
  document.addEventListener('visibilitychange', updatePlayback)
}
