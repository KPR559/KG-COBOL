import { useEffect, useState } from 'react'
import { getReasoning, downloadSemanticAnalysisReport } from '../api/client'

/** Prefer API confidence (0–1); fallback matches backend heuristics when missing. */
function confidenceFor(rule) {
  if (rule?.confidence != null && !Number.isNaN(Number(rule.confidence))) {
    const value = Number(rule.confidence)
    return value <= 1 ? Math.round(value * 100) : Math.round(value)
  }
  if (!rule?.code) return 72
  const hasCondition = /IF|EVALUATE|WHEN/i.test(rule.code)
  const hasMove = /MOVE|COMPUTE|CALL/i.test(rule.code)
  return Math.min(96, 74 + (hasCondition ? 12 : 0) + (hasMove ? 8 : 0))
}

function downloadCsv(data) {
  const rows = [
    ['Source program location', 'Line', 'Identifier', 'Rule type', 'Confidence', 'Code'],
    ...(data.hidden_rules || []).map((rule) => [
      rule.file,
      rule.line,
      rule.field || '',
      rule.rule_type,
      `${confidenceFor(rule)}%`,
      rule.code || '',
    ]),
  ]
  const csv = rows.map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(',')).join('\n')
  const blob = new Blob([csv], { type: 'text/csv' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'business-rule-discovery.csv'
  link.click()
  URL.revokeObjectURL(url)
}

export default function Reasoning() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [activeTab, setActiveTab] = useState('rules')

  useEffect(() => {
    getReasoning()
      .then(({ data }) => setData(data))
      .catch(() => setData(null))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="page" style={{ padding: '4rem 0', textAlign: 'center' }}>
        <p className="loading">Loading reasoning results…</p>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page" style={{ padding: '4rem 0', textAlign: 'center' }}>
        <p className="subtitle">Upload COBOL on the Dashboard first, then return here for rules and modernization insights.</p>
      </div>
    )
  }

  return (
    <div className="page reasoning-page">
      <header className="page-header compact">
        <div>
          <h1>Modernization Insights</h1>
          <p className="subtitle">
            Business rules, duplicate logic, and modernization suggestions derived from your ingested source and graph.
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn secondary" onClick={() => downloadCsv(data)}>
            Export CSV
          </button>
          <button
            type="button"
            className="btn secondary"
            onClick={async () => {
              try {
                const response = await downloadSemanticAnalysisReport()
                const url = window.URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }))
                const link = document.createElement('a')
                link.href = url
                link.setAttribute('download', 'semantic_analysis_report.pdf')
                document.body.appendChild(link)
                link.click()
                link.remove()
                window.URL.revokeObjectURL(url)
              } catch (error) {
                console.error(error)
                window.alert('Report download failed. Ensure the backend is running and try again.')
              }
            }}
          >
            Download PDF Report
          </button>
        </div>
      </header>

      {/* Tabs */}
      <div className="semantic-controls" style={{ padding: '0.75rem', marginBottom: '2rem' }}>
        <div className="preset-buttons" style={{ justifyContent: 'center' }}>
          <button
            type="button"
            className={`preset-btn ${activeTab === 'rules' ? 'active' : ''}`}
            onClick={() => setActiveTab('rules')}
            style={{ padding: '0.6rem 1.5rem', fontSize: '0.9rem' }}
          >
            📋 Discovered Business Rules ({data.hidden_rules?.length || 0})
          </button>
          <button
            type="button"
            className={`preset-btn ${activeTab === 'duplicates' ? 'active' : ''}`}
            onClick={() => setActiveTab('duplicates')}
            style={{ padding: '0.6rem 1.5rem', fontSize: '0.9rem' }}
          >
            ⚠️ Duplicate Logics ({data.duplicates?.length || 0})
          </button>
          <button
            type="button"
            className={`preset-btn ${activeTab === 'modernization' ? 'active' : ''}`}
            onClick={() => setActiveTab('modernization')}
            style={{ padding: '0.6rem 1.5rem', fontSize: '0.9rem' }}
          >
            🚀 Modernization Roadmap ({data.modernization?.length || 0})
          </button>
        </div>
      </div>

      {activeTab === 'rules' && (
        <section className="report-section">
          <h2>Discovered Business Rules</h2>
          <p className="subtitle" style={{ marginBottom: '1.5rem' }}>
            Systematic semantic resolution of MOVE statements, control paths, and state conditions
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Source File</th>
                  <th>Line</th>
                  <th>Associated Identifier</th>
                  <th>Condition Category</th>
                  <th>Rule Confidence</th>
                  <th>Extracted Business Logic</th>
                </tr>
              </thead>
              <tbody>
                {data.hidden_rules?.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <span>📄</span> <strong>{r.file}</strong>
                      </span>
                    </td>
                    <td>
                      <span style={{ color: 'var(--text-muted)', fontFamily: 'monospace' }}>
                        L{r.line}
                      </span>
                    </td>
                    <td>
                      {r.field ? (
                        <code style={{ color: 'var(--cyber-blue)', fontWeight: '600' }}>
                          {r.field}
                        </code>
                      ) : (
                        <span style={{ color: 'var(--text-muted)' }}>—</span>
                      )}
                    </td>
                    <td>
                      <span className="tag">{r.rule_type}</span>
                    </td>
                    <td>
                      <span className="confidence-pill">{confidenceFor(r)}%</span>
                    </td>
                    <td>
                      <pre
                        style={{
                          margin: 0,
                          padding: '0.4rem 0.75rem',
                          background: 'rgba(0,0,0,0.2)',
                          border: '1px solid var(--border-light)',
                          borderRadius: '6px',
                          color: '#a5b4fc',
                          fontSize: '0.82rem',
                          overflowX: 'auto',
                        }}
                      >
                        {r.code}
                      </pre>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {activeTab === 'duplicates' && (
        <section className="report-section">
          <h2>Duplicate Logic Warnings</h2>
          <p className="subtitle" style={{ marginBottom: '1.5rem' }}>
            Highly-redundant logic blocks representing opportunities for COPY copybook refactoring
          </p>
          {data.duplicates?.length ? (
            <ul className="dup-list">
              {data.duplicates.map((d, i) => (
                <li key={i}>
                  <code style={{ fontSize: '0.9rem', color: '#fca5a5' }}>{d.logic}</code>
                  <span>
                    Shared in: <strong>{d.programs.join(', ')}</strong> ({d.occurrences}×)
                  </span>
                  <span className={`severity ${d.severity}`}>{d.severity} Priority</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="graph-empty" style={{ height: '200px' }}>
              <p>No duplicate logic loops discovered in source files.</p>
            </div>
          )}
        </section>
      )}

      {activeTab === 'modernization' && (
        <section className="report-section">
          <h2>Service Boundary Recommendations</h2>
          <p className="subtitle" style={{ marginBottom: '2rem' }}>
            Domain decomposition suggestions generated using graph coupling metrics (out-degree call-volumes)
          </p>
          <div className="suggestion-cards">
            {data.modernization?.map((m, i) => (
              <div key={i} className={`suggestion-card`} style={{ 
                borderLeft: `4px solid ${
                  m.priority === 'high' 
                    ? 'var(--danger-crimson)' 
                    : m.priority === 'medium' 
                      ? 'var(--cyber-blue)' 
                      : 'var(--success-emerald)'
                }`
              }}>
                <span className={`priority ${m.priority}`}>{m.priority} extraction</span>
                <strong>{m.program} Service Component</strong>
                <p>{m.suggestion}</p>
                {m.metrics && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', marginTop: 'auto' }}>
                    <small>
                      Inbound Mappings: <strong style={{ color: '#fff' }}>{m.metrics.in_degree}</strong>
                    </small>
                    <small>
                      Outbound Mappings: <strong style={{ color: '#fff' }}>{m.metrics.out_degree}</strong>
                    </small>
                    <small>
                      CALL Operations: <strong style={{ color: '#fff' }}>{m.metrics.call_count}</strong>
                    </small>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
