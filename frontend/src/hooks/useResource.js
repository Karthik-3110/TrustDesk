import { useEffect, useState } from 'react'
import api from '../services/api/axios'

// Keep only the current request. A scope change immediately hides prior data.
export function useResource(url, revision = 0, delay = 0, retain = false) {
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
            set((old) => ({
              ...(retain && old.url === url ? old : {}),
              error: err.message,
              url,
              revision,
            }))
        })
    }, delay)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [url, revision, delay, retain])
  if (retain && state.url === url && state.data)
    return {
      ...state,
      loading: state.revision !== revision,
      replace: (data) =>
        set((old) =>
          old.url === url &&
          old.revision === revision &&
          old.data.version <= data.version
            ? { ...old, data, error: null }
            : old,
        ),
    }
  return state.url === url && state.revision === revision
    ? state
    : { loading: !!url }
}
