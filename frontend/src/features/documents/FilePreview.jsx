import { useState, useEffect } from 'react'
import api from '../../services/api/axios'

export function FilePreview({ path, name, type }) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let local
    api
      .get(path, {
        responseType: 'blob',
        signal: controller.signal,
        timeout: 60000,
      })
      .then(({ data }) => {
        if (controller.signal.aborted) return
        local = URL.createObjectURL(data)
        setUrl(local)
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError(
            'File unavailable. Check your permissions or contact the organization.',
          )
      })
    return () => {
      controller.abort()
      if (local) URL.revokeObjectURL(local)
    }
  }, [path])
  if (error) return <p role="alert">{error}</p>
  if (!url) return <p role="status">Opening file…</p>
  return (
    <div className="stack">
      {type === 'application/pdf' ? (
        <iframe
          title={name}
          src={url}
          style={{ width: '100%', height: '60dvh' }}
        />
      ) : type?.startsWith('image/') && type !== 'image/tiff' ? (
        <img src={url} alt={name} className="max-h-96 object-contain" />
      ) : null}
      <a className="btn" href={url} download={name}>
        Download file
      </a>
    </div>
  )
}
