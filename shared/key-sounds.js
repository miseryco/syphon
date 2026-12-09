import spriteUrl from '../assets/sounds/uhk-soft.mp3?url'

// The store keys click like Josh Comeau's UHK60 (“uhk-soft” from button-sounds
// 1.0.2, MIT; see assets/sounds/LICENSE). scripts/make-key-sounds.py packs its six
// presses and releases into alternating 180 ms slots, each sound 30 ms in.
const SLOT = 0.18
const LEAD = 0.03
const LENGTH = 0.15
const PAIRS = 6
// Audio takes up to about 200 ms to start the first time. A click any later than
// this after its key moved sounds like a glitch.
const LATE = 150
// Quiet keys let the audio device go after this long, so the page doesn't keep
// the computer awake.
const REST = 5000
// Chrome takes about a second to start its audio service, and an AudioContext
// built before then stalls the page until it has. Loading ten milliseconds of
// silence starts the service without a stall.
const SILENCE = 'data:audio/wav;base64,UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA=='

let sprite
let context
let probe
let awake = false
let resting
let held = null
let last = Math.floor(Math.random() * PAIRS)

// Decoders trim different amounts of the MP3 encoder delay, so find where the
// first press actually starts.
function firstSound(buffer) {
  const slot = buffer.getChannelData(0).subarray(0, Math.round(SLOT * buffer.sampleRate))
  const start = slot.findIndex(sample => Math.abs(sample) > 0.005)
  return start < 0 ? LEAD : start / buffer.sampleRate
}

// Decoding offline needs no user activation, so the sprite is ready before the
// first press.
function load() {
  sprite ??= fetch(spriteUrl)
    .then(response => (response.ok ? response.arrayBuffer() : Promise.reject(new Error(response.statusText))))
    .then(data => new OfflineAudioContext(1, 1, 48000).decodeAudioData(data))
    .then(buffer => ({ buffer, lag: firstSound(buffer) - LEAD }))
  sprite.catch(() => {})
}

function warm() {
  if (probe) return
  probe = new Audio(SILENCE)
  probe.oncanplaythrough = probe.onerror = () => {
    probe.oncanplaythrough = probe.onerror = null
    probe.removeAttribute('src')
    probe.load()
    awake = true
    if (context === null) open()
  }
}

function open() {
  context ??= new AudioContext()
  rest()
}

function rest() {
  clearTimeout(resting)
  resting = setTimeout(() => context.suspend().catch(() => {}), REST)
}

// Pointing at or focusing a key builds the context ahead of the press. Firefox
// still takes a quarter second the first time, which the hover usually covers.
// Browsers hold the context suspended until the visitor first presses something.
function prepare() {
  load()
  warm()
  if (context === undefined) {
    context = null
    if (awake) open()
  } else if (context && navigator.userActivation?.hasBeenActive) {
    context.resume().catch(() => {})
    rest()
  }
}

// Browsers start audio for a mouse button or key going down, or a finger
// lifting. After the first of those, they let it resume at any time.
function wake(activating) {
  if (context?.state === 'running') return true
  if (activating) {
    context ??= new AudioContext()
    return true
  }
  return Boolean(context && navigator.userActivation?.hasBeenActive)
}

function play(slot, requested, wanted = () => true) {
  clearTimeout(resting)
  // Firefox and Safari answer resume() a moment later even when audio already runs.
  Promise.all([sprite, context.state === 'running' || context.resume()]).then(([{ buffer, lag }]) => {
    rest()
    if (performance.now() - requested > LATE || !wanted()) return
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    source.start(0, Math.max(0, slot * SLOT + LEAD + lag - 0.005), LENGTH + 0.005)
  }, rest)
}

function press(id, activating) {
  load()
  // Any recording except the one just played.
  last = (last + 1 + Math.floor(Math.random() * (PAIRS - 1))) % PAIRS
  const key = (held = { id, pair: last, sounded: wake(activating) })
  // A press that can't sound before the key comes back up would cover the release.
  if (key.sounded) play(2 * last, performance.now(), () => held === key)
}

function lift(id, activating, cancelled = false) {
  if (held?.id !== id) return
  const { pair, sounded } = held
  held = null
  if ((sounded || !cancelled) && wake(activating)) play(2 * pair + 1, performance.now())
}

const keyboards = document.querySelectorAll('.store-actions')
if (keyboards.length && 'AudioContext' in window && 'OfflineAudioContext' in window) {
  // A visitor's first move is often the one toward a key, so don't wait for it.
  addEventListener('load', () => (window.requestIdleCallback ?? setTimeout)(warm), { once: true })
  for (const keys of keyboards) {
    keys.addEventListener('pointerover', prepare)
    keys.addEventListener('focusin', prepare)
    // A touch listener also lets iOS Safari apply :active, so a tapped key sinks.
    keys.addEventListener('touchstart', load, { passive: true })
    keys.addEventListener('pointerdown', event => {
      if (event.isPrimary && event.button === 0 && event.target.closest('.get-syphon')) {
        press(event.pointerId, event.pointerType === 'mouse')
      }
    })
    keys.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.repeat && event.target.closest('.get-syphon')) press('Enter', true)
    })
    keys.addEventListener('keyup', event => {
      if (event.key === 'Enter') lift('Enter', false)
    })
  }
  addEventListener('pointerup', event => lift(event.pointerId, event.pointerType !== 'mouse'))
  addEventListener('pointercancel', event => lift(event.pointerId, false, true))
}
