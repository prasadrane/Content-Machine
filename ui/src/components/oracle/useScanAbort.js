import { useCallback, useEffect, useRef } from 'react'

/** Owns the AbortController of the running scan; aborts it on unmount. */
export function useScanAbort() {
  const ref = useRef(null)
  const begin = useCallback(() => {
    ref.current?.abort()
    ref.current = new AbortController()
    return ref.current.signal
  }, [])
  const stop = useCallback(() => ref.current?.abort(), [])
  useEffect(() => () => ref.current?.abort(), [])
  return { begin, stop }
}

export const isAbortError = (err) => err?.name === 'AbortError'
