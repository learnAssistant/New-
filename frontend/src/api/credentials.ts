// Keep credentials in module memory only. No Redux actions, storage, URLs or logs.
export const DEFAULT_ADDRESS = 'http://127.0.0.1:8000'
let current: { origin: string; token: string } | null = null

export function normalizeAddress(value: string): string {
  const input = value.trim()
  const url = new URL(input.includes('://') ? input : 'http://' + input)
  if (url.protocol !== 'http:' || !['localhost', '127.0.0.1'].includes(url.hostname)
    || url.username || url.password || url.pathname !== '/' || url.search || url.hash || !url.port) {
    throw new Error('Enter a local HTTP address and port, such as 127.0.0.1:8000.')
  }
  return url.origin
}
export function setCredentials(origin: string, token: string) {
  current = { origin: normalizeAddress(origin), token: token.trim() }
}
export function getCredentials() { return current }
export function clearCredentials() { current = null }
