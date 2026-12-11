/** Returns the URL only when it is an absolute http(s) URL; otherwise null. */
export function safeHttpUrl(url) {
  if (typeof url !== 'string' || !url.trim()) return null
  try {
    const parsed = new URL(url.trim())
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? url.trim() : null
  } catch {
    return null
  }
}
