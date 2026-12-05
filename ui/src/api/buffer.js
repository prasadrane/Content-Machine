import { fetchJson } from './client'

// Local-only Buffer scheduling. The server sends the approved export it loads
// itself; the client only names the version, channels and timing.
export const getBufferChannels = () => fetchJson('/api/workflow/buffer/channels')

export const scheduleWithBuffer = (itemId, versionId, body) => fetchJson(
  `/api/workflow/items/${encodeURIComponent(itemId)}/exports/${encodeURIComponent(versionId)}/buffer`,
  { method: 'POST', body },
)
