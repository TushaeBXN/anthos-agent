// Hosted services run by the upstream project that Anthos Agent was forked
// from. They are not offered in the desktop app. Backend support stays, so
// anyone already connected still sees their account and can remove it.
const HIDDEN_PROVIDER_IDS = new Set(['anthos'])

export const isOfferedProvider = (id: string, connected = false): boolean =>
  connected || !HIDDEN_PROVIDER_IDS.has(id.toLowerCase())
