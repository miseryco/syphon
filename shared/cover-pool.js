const canvas = document.querySelector('[data-cover-pool]')
const impact = document.querySelector('[data-pool-impact]')
const pour = document.querySelector('[data-pour-loop]')

if (canvas && impact && pour && 'IntersectionObserver' in window && 'ResizeObserver' in window) {
  mountCover(canvas, impact, pour)
}

function smoothstep(from, to, value) {
  const t = Math.min(1, Math.max(0, (value - from) / (to - from)))
  return t * t * (3 - 2 * t)
}

// Draws the amber pool under the pour, in CSS pixels measured from the impact.
// A crown spreads in the Blender pour once per period, and a wave leaves its edge
// each time. Faint light from the rings and from refraction drifts just under the
// surface.
function createPool(canvas, period) {
  const context = canvas.getContext('2d')
  if (!context) return null
  const crest = 2.71
  // Refracted light has no fine detail, so it is computed on a coarse grid and scaled up.
  const cell = 6
  const caustics = document.createElement('canvas')
  const causticContext = caustics.getContext('2d')
  const rings = document.createElement('canvas')
  const ringContext = rings.getContext('2d')
  let width, height, impactX, waterline, scale, ratioX, ratioY
  let causticPixels, ringPixels, ringLeft, ringTop, causticSwell, ringSwell

  function swell(across, beat) {
    // Keep the centre low so the rendered crown shows above the surface.
    const wave = smoothstep(6, 26, across) * (1 - smoothstep(26, 130, across)) * crest *
      (0.5 + 0.5 * Math.cos(across * 0.239 - beat - 1.16)) ** 2
    return scale * ((1 - smoothstep(3, 116, across)) * 1.1 + wave)
  }

  function pixels(target, columns, rows) {
    target.width = columns
    target.height = rows
    const image = target.getContext('2d').createImageData(columns, rows)
    for (let i = 0; i < image.data.length; i += 4) image.data.set([255, 232, 184], i)
    return image
  }

  function resize(cssWidth, cssHeight, impactLeft, waterlineTop) {
    width = cssWidth
    height = cssHeight
    impactX = impactLeft
    waterline = waterlineTop
    scale = Math.min(1.15, Math.max(0.45, width / 1200))
    ratioX = canvas.width / width
    ratioY = canvas.height / height

    const lightBottom = Math.min(canvas.height, Math.ceil((waterline + 330) * ratioY))
    causticPixels = pixels(caustics, Math.ceil(canvas.width / cell), Math.max(1, Math.ceil(lightBottom / cell)))
    causticSwell = new Float32Array(causticPixels.width)

    // The rings fade out 131 scaled pixels from the impact, flattened by perspective.
    const reach = 131 * scale
    ringLeft = Math.max(0, Math.floor((impactX - reach) * ratioX))
    ringTop = Math.max(0, Math.floor((waterline - scale * (1.1 + crest)) * ratioY))
    const ringRight = Math.min(canvas.width, Math.ceil((impactX + reach) * ratioX))
    const ringBottom = Math.min(canvas.height, Math.ceil((waterline + reach / 1.7) * ratioY))
    ringPixels = pixels(rings, Math.max(1, ringRight - ringLeft), Math.max(1, ringBottom - ringTop))
    ringSwell = new Float32Array(ringPixels.width)
  }

  function draw(time) {
    const beat = 2 * Math.PI * time / period
    context.globalCompositeOperation = 'source-over'
    context.setTransform(ratioX, 0, 0, ratioY, 0, 0)
    context.clearRect(0, 0, width, height)
    context.beginPath()
    context.moveTo(0, waterline)
    const reach = 130 * scale
    const last = Math.min(width, impactX + reach)
    for (let x = Math.max(0, impactX - reach); x < last; x += 1 / ratioX) {
      context.lineTo(x, waterline - swell(Math.abs(x - impactX) / scale, beat))
    }
    context.lineTo(width, waterline)
    context.lineTo(width, height)
    context.lineTo(0, height)
    context.closePath()
    context.fillStyle = '#f79836'
    context.fill()

    // Refraction bends the fine bands into an irregular field under the surface.
    const caustic = causticPixels.data
    for (let column = 0; column < causticPixels.width; column++) {
      const x = (column + 0.5) * cell / ratioX - impactX
      causticSwell[column] = swell(Math.abs(x) / scale, beat)
    }
    for (let row = 0, i = 3; row < causticPixels.height; row++) {
      const y = (row + 0.5) * cell / ratioY - waterline
      const deep = 1 - smoothstep(35, 330, y)
      for (let column = 0; column < causticPixels.width; column++, i += 4) {
        const fade = smoothstep(0, 24, y + causticSwell[column]) * deep
        if (fade === 0) {
          caustic[i] = 0
          continue
        }
        let lightX = ((column + 0.5) * cell / ratioX - impactX) * 0.019
        let lightY = y * 0.019
        lightX += 0.56 * Math.sin(lightY * 1.6 - time * 0.46)
        lightY += 0.68 * Math.sin(lightX * 1.7 + time * 0.32)
        const bands = Math.cos(lightX * 2.1 + lightY * 1.3 + time * 0.47) +
          Math.cos(lightX * 1.1 - lightY * 2.2 - time * 0.38) +
          Math.cos(lightX * 3.05 - lightY * 0.41 + time * 0.29)
        caustic[i] = 255 * 0.037 * smoothstep(1.15, 2.65, bands) * fade
      }
    }

    // Light rings leave the impact with each wave.
    const ring = ringPixels.data
    for (let column = 0; column < ringPixels.width; column++) {
      const x = (ringLeft + column + 0.5) / ratioX - impactX
      ringSwell[column] = swell(Math.abs(x) / scale, beat)
    }
    for (let row = 0, i = 3; row < ringPixels.height; row++) {
      const y = (ringTop + row + 0.5) / ratioY - waterline
      const deep = 1 - smoothstep(35, 330, y)
      for (let column = 0; column < ringPixels.width; column++, i += 4) {
        const x = (ringLeft + column + 0.5) / ratioX - impactX
        const distance = Math.sqrt(x * x + y * y * 2.89) / scale
        if (distance >= 131) {
          ring[i] = 0
          continue
        }
        const fade = smoothstep(0, 24, y + ringSwell[column]) * deep
        ring[i] = 255 * 0.036 * fade * (1 - smoothstep(18, 131, distance)) *
          (0.5 + 0.5 * Math.cos(distance * 0.333 - beat + 1.57)) ** 5
      }
    }

    causticContext.putImageData(causticPixels, 0, 0)
    ringContext.putImageData(ringPixels, 0, 0)
    context.setTransform(1, 0, 0, 1, 0, 0)
    context.globalCompositeOperation = 'source-atop'
    context.drawImage(caustics, 0, 0, caustics.width * cell, caustics.height * cell)
    context.drawImage(rings, ringLeft, ringTop)
  }

  return { resize, draw }
}

// One clock drives the Blender pour and the pool, so a ripple leaves the impact
// as each crown in the rendered stream spreads.
function mountCover(canvas, impact, pour) {
  const surface = canvas.parentElement
  const pourBox = pour.parentElement
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)')
  const fps = Number(pour.dataset.fps)
  const frameCount = Number(pour.dataset.frames)
  const columns = Number(pour.dataset.columns)
  const frameInterval = 1000 / fps
  const pixelBudget = 360_000
  const pourContext = pour.getContext('2d')
  // The loop layers its splash three times, a third of a loop apart.
  const pool = createPool(canvas, frameCount / fps / 3)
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

    const spout = impact.getBoundingClientRect()
    const resolution = Math.min(1, Math.sqrt(pixelBudget / (bounds.width * bounds.height)))
    const width = Math.max(1, Math.round(bounds.width * resolution))
    const height = Math.max(1, Math.round(bounds.height * resolution))
    if (canvas.width !== width) canvas.width = width
    if (canvas.height !== height) canvas.height = height
    pool.resize(
      bounds.width,
      bounds.height,
      spout.left + spout.width / 2 - bounds.left,
      surface.getBoundingClientRect().top - bounds.top,
    )
    needsLayout = false
    return true
  }

  function drawPour() {
    const index = Math.round(elapsed * fps) % frameCount
    if (index === shownFrame) return
    shownFrame = index
    const { width, height } = pour
    pourContext.clearRect(0, 0, width, height)
    pourContext.drawImage(
      frames,
      (index % columns) * width, Math.floor(index / columns) * height, width, height,
      0, 0, width, height,
    )
    pourBox.setAttribute('data-playing', '')
  }

  function render() {
    if (pool && (!needsLayout || updateLayout())) {
      pool.draw(elapsed)
      canvas.setAttribute('data-pool-ready', '')
    }
    if (frames && !reducedMotion.matches) drawPour()
  }

  function animate(now) {
    frame = requestAnimationFrame(animate)
    const delta = previousFrame === null ? 0 : now - previousFrame
    if (!needsLayout && previousFrame !== null && delta < frameInterval - 1) return
    previousFrame = now
    elapsed += delta / 1000
    render()
  }

  // Reduce Motion and the moments before the loop loads show the first frame of both.
  function renderStill() {
    if (still !== null) return
    still = requestAnimationFrame(() => {
      still = null
      render()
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
      updatePlayback()
    }, () => {})
  }

  function updatePlayback() {
    const motion = !reducedMotion.matches
    if (motion && !loading) loadFrames()

    if (visible && !document.hidden && motion && frames) {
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
  intersection.observe(surface.parentElement)

  const resize = new ResizeObserver(() => {
    needsLayout = true
    if (frame === null && visible) renderStill()
  })
  resize.observe(canvas)
  resize.observe(impact.parentElement)
  window.addEventListener('resize', () => { needsLayout = true })
  reducedMotion.addEventListener('change', updatePlayback)
  document.addEventListener('visibilitychange', updatePlayback)
}
