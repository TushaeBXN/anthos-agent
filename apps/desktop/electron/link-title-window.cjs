'use strict'

// Hidden BrowserWindow used by tier-2 link-title resolution: when curl can't
// read a page <title> (bot walls, JS-rendered pages), we briefly load the URL
// in an offscreen window and read its title. That window loads arbitrary
// user-linked pages — including YouTube/`watch` URLs that autoplay — so it must
// never be allowed to emit sound.

function linkTitleWindowOptions(partitionSession) {
  return {
    show: false,
    width: 1280,
    height: 800,
    webPreferences: {
      backgroundThrottling: false,
      contextIsolation: true,
      javascript: true,
      nodeIntegration: false,
      sandbox: true,
      session: partitionSession,
      webSecurity: true
    }
  }
}

// Create the offscreen title-fetch window and immediately mute it. Without the
// mute, autoplaying media on the loaded page (e.g. a YouTube link) leaks ~2s of
// audio every time a session containing such links is re-rendered. See #49505.
function createLinkTitleWindow(BrowserWindow, partitionSession) {
  const window = new BrowserWindow(linkTitleWindowOptions(partitionSession))

  try {
    window.webContents.setAudioMuted(true)
  } catch {
    // webContents may be unavailable in degraded/headless environments; muting
    // is best-effort and the window is destroyed within a few seconds anyway.
  }

  return window
}

// Safely read the page title from a hidden BrowserWindow even if `window` or
// its `webContents` was already destroyed during teardown (prevents uncaught
// `TypeError: Object has been destroyed` exceptions inside timers).
function readLinkTitleSafely(window) {
  if (!window) return ''
  try {
    if (typeof window.isDestroyed === 'function' && window.isDestroyed()) return ''
    const wc = window.webContents
    if (!wc || (typeof wc.isDestroyed === 'function' && wc.isDestroyed())) return ''
    return (typeof wc.getTitle === 'function' ? wc.getTitle() : '') || ''
  } catch {
    return ''
  }
}

// Reject incomplete streaming URLs (e.g. `https://www/`, `https://www.note/`,
// `https://www.notebookcheck/`) and non-http(s) schemes before spawning curl or
// a hidden BrowserWindow.
function isResolvableLinkTitleUrl(rawUrl) {
  const value = String(rawUrl || '').trim()
  if (!value) return false
  try {
    const parsed = new URL(value)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false
    const host = parsed.hostname.toLowerCase()
    if (!host || host === 'www' || !host.includes('.')) return false
    const labels = host.split('.').filter(Boolean)
    if (labels.length < 2) return false
    if (labels[0] === 'www' && labels.length < 3) return false
    const tld = labels[labels.length - 1]
    if (tld.length < 2) return false
    return true
  } catch {
    return false
  }
}

module.exports = {
  createLinkTitleWindow,
  isResolvableLinkTitleUrl,
  linkTitleWindowOptions,
  readLinkTitleSafely
}
