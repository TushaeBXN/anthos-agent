const assert = require('node:assert/strict')
const test = require('node:test')

const {
  createLinkTitleWindow,
  isResolvableLinkTitleUrl,
  linkTitleWindowOptions,
  readLinkTitleSafely
} = require('./link-title-window.cjs')

function makeFakeBrowserWindow() {
  const calls = { audioMuted: [] }
  const FakeBrowserWindow = function (options) {
    this.options = options
    this.webContents = {
      setAudioMuted(value) {
        calls.audioMuted.push(value)
      }
    }
  }

  return { FakeBrowserWindow, calls }
}

test('linkTitleWindowOptions keeps the offscreen, hardened defaults', () => {
  const session = { id: 'link-titles' }
  const options = linkTitleWindowOptions(session)

  assert.equal(options.show, false)
  assert.equal(options.webPreferences.session, session)
  assert.equal(options.webPreferences.contextIsolation, true)
  assert.equal(options.webPreferences.sandbox, true)
  assert.equal(options.webPreferences.nodeIntegration, false)
})

test('createLinkTitleWindow mutes audio so historical links never autoplay sound', () => {
  // Regression for #49505: the hidden title-fetch window loaded YouTube/watch
  // URLs (to read their <title>) without muting, leaking ~2s of audio on every
  // history re-render.
  const { FakeBrowserWindow, calls } = makeFakeBrowserWindow()

  const window = createLinkTitleWindow(FakeBrowserWindow, { id: 'link-titles' })

  assert.ok(window instanceof FakeBrowserWindow)
  assert.deepEqual(calls.audioMuted, [true])
})

test('createLinkTitleWindow still returns the window if muting throws', () => {
  const ThrowingBrowserWindow = function (options) {
    this.options = options
    this.webContents = {
      setAudioMuted() {
        throw new Error('webContents unavailable')
      }
    }
  }

  const window = createLinkTitleWindow(ThrowingBrowserWindow, { id: 'link-titles' })

  assert.ok(window instanceof ThrowingBrowserWindow)
})

test('readLinkTitleSafely returns empty string when window or webContents is destroyed or throws', () => {
  assert.equal(readLinkTitleSafely(null), '')
  assert.equal(readLinkTitleSafely({ isDestroyed: () => true, webContents: { getTitle: () => 'Nope' } }), '')
  assert.equal(
    readLinkTitleSafely({
      isDestroyed: () => false,
      webContents: { isDestroyed: () => true, getTitle: () => 'Nope' }
    }),
    ''
  )
  assert.equal(
    readLinkTitleSafely({
      isDestroyed: () => false,
      webContents: {
        isDestroyed: () => false,
        getTitle: () => {
          throw new TypeError('Object has been destroyed')
        }
      }
    }),
    ''
  )
  assert.equal(
    readLinkTitleSafely({
      isDestroyed: () => false,
      webContents: { isDestroyed: () => false, getTitle: () => 'Alienware m16 R2 Review' }
    }),
    'Alienware m16 R2 Review'
  )
})

test('isResolvableLinkTitleUrl skips partial streaming URLs and non-http schemes', () => {
  assert.equal(isResolvableLinkTitleUrl(''), false)
  assert.equal(isResolvableLinkTitleUrl('https://www/'), false)
  assert.equal(isResolvableLinkTitleUrl('https://www.note/'), false)
  assert.equal(isResolvableLinkTitleUrl('https://www.notebookcheck/'), false)
  assert.equal(isResolvableLinkTitleUrl('https://www.notebook/'), false)
  assert.equal(isResolvableLinkTitleUrl('https://example.c/'), false)
  assert.equal(isResolvableLinkTitleUrl('javascript:alert(1)'), false)
  assert.equal(isResolvableLinkTitleUrl('file:///etc/passwd'), false)

  assert.equal(isResolvableLinkTitleUrl('https://www.notebookcheck.net/Alienware-m16-R2.html'), true)
  assert.equal(isResolvableLinkTitleUrl('https://espn.com/nba'), true)
  assert.equal(isResolvableLinkTitleUrl('http://example.org/test'), true)
})
