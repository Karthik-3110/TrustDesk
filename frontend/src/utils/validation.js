/**
 * Shared frontend validation and FastAPI error mapping helpers.
 */

export function normalizeWebsiteUrl(raw) {
  const trimmed = String(raw ?? '').trim()
  if (!trimmed) return { valid: true, value: '' }
  const candidate = trimmed.includes('://') ? trimmed : `https://${trimmed}`
  if (candidate.startsWith('//') || /\s/.test(candidate)) {
    return {
      valid: false,
      error: 'Enter a valid website, for example https://example.com.',
    }
  }
  try {
    const parsed = new URL(candidate)
    if (!['http:', 'https:'].includes(parsed.protocol)) {
      return {
        valid: false,
        error: 'Enter a valid website, for example https://example.com.',
      }
    }
    if (parsed.username || parsed.password) {
      return {
        valid: false,
        error: 'Use a public website address without credentials.',
      }
    }
    const host = parsed.hostname.toLowerCase()
    if (
      !host.includes('.') ||
      host.startsWith('.') ||
      host.endsWith('.') ||
      host.includes('..')
    ) {
      return {
        valid: false,
        error: 'Enter a valid website, for example https://example.com.',
      }
    }
    return { valid: true, value: candidate }
  } catch {
    return {
      valid: false,
      error: 'Enter a valid website, for example https://example.com.',
    }
  }
}

/**
 * Extracts { fieldName: message } from FastAPI/Pydantic validation errors.
 * Returns { fieldErrors, formError }.
 */
export function extractFieldErrors(err, aliases = {}) {
  const detail = err?.data?.detail
  const fieldErrors = {}
  if (Array.isArray(detail)) {
    for (const item of detail) {
      const loc = Array.isArray(item?.loc) ? item.loc : []
      // Drop leading 'body', 'query', 'path'
      const parts = loc.filter((p) => !['body', 'query', 'path'].includes(p))
      const rawKey = parts.length ? String(parts[parts.length - 1]) : ''
      const key = aliases[rawKey] || rawKey
      let msg = String(item?.msg || 'Invalid value.').replace(
        /^Value error,\s*/i,
        '',
      )
      if (key === 'website' && /url/i.test(msg)) {
        msg = 'Enter a valid website, for example https://example.com.'
      }
      if (key) {
        if (!fieldErrors[key]) fieldErrors[key] = msg
      }
    }
    const hasFields = Object.keys(fieldErrors).length > 0
    return {
      fieldErrors,
      formError: hasFields ? '' : err?.message || 'Please check your input.',
    }
  }
  return {
    fieldErrors,
    formError: err?.message || 'Something went wrong. Please try again.',
  }
}

export function focusFieldByName(name) {
  if (!name || typeof document === 'undefined') return
  const el =
    document.querySelector(`[data-field="${name}"]`) ||
    document.querySelector(`[name="${name}"]`)
  if (el && typeof el.focus === 'function') {
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el.focus()
  }
}
