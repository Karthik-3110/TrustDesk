export function formatBytes(n) {
  return n < 1024
    ? n + ' B'
    : n < 1048576
      ? Math.ceil(n / 1024) + ' KB'
      : (n / 1048576).toFixed(1) + ' MB'
}

export function scanLabel(doc) {
  return doc.extraction_status === 'completed'
    ? doc.scan_status.replaceAll('_', ' ')
    : 'extraction ' + doc.extraction_status.replaceAll('_', ' ')
}

export function DocumentFields({
  fields,
  patch,
  categories,
  publish,
  editing = false,
}) {
  const bind = (key) => ({
    value: fields[key] || '',
    onChange: (e) => patch({ [key]: e.target.value }),
  })
  return (
    <div className="stack">
      {(editing || publish) && (
        <label className="field">
          {publish ? 'Public title' : 'Document title'}
          <input
            required
            minLength={2}
            maxLength={255}
            {...bind('public_title')}
          />
        </label>
      )}
      <label className="field">
        Category
        <select {...bind('category_id')}>
          <option value="">Uncategorized</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      {(publish || editing) && (
        <>
          <label className="field">
            Description
            <textarea
              required={publish}
              minLength={publish ? 5 : 0}
              maxLength={4000}
              {...bind('public_description')}
            />
          </label>
          <label className="field">
            Tags, separated by commas
            <input {...bind('tags')} />
          </label>
        </>
      )}
      {publish && (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={!!fields.allow_public_download}
              onChange={(e) =>
                patch({ allow_public_download: e.target.checked })
              }
            />
            Allow downloads
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={!!fields.require_visitor_login}
              onChange={(e) =>
                patch({ require_visitor_login: e.target.checked })
              }
            />
            Require visitor login
          </label>
        </>
      )}
    </div>
  )
}
