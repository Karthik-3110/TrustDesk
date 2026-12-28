import { useEffect, useState } from 'react'
import api from '../services/api/axios'

// Keep only the current request. A scope change immediately hides prior data.
export function useResource(url, revision = 0, delay = 0) {
  const [state, set] = useState({})
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      api
        .get(url, { signal: controller.signal })
        .then(({ data, headers }) => {
          if (!controller.signal.aborted)
            set({ data, more: headers['x-has-more'] === 'true', url, revision })
        })
        .catch((err) => {
          if (!controller.signal.aborted)
            set({ error: err.message, url, revision })
        })
    }, delay)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [url, revision, delay])
  return state.url === url && state.revision === revision
    ? state
    : { loading: !!url }
}
