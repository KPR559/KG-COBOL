import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  clearWorkspace,
  getDashboardSummary,
  getReasoning,
  uploadBatch,
  uploadFile,
} from '../api/client'

const palette = ['blue', 'green', 'purple', 'orange', 'red', 'teal']

function percent(value) {
  return `${Math.max(0, Math.min(100, Math.round(value)))}%`
}

function compactNumber(value) {
  return Number(value || 0).toLocaleString('en-US')
}

function pctDisplay(value) {
  const n = Number(value)
  if (!Number.isFinite(n) || n <= 0) return '0%'
  if (n <= 1) return percent(n * 100)
  return percent(n)
}

export default function Dashboard() {
  const fileInputRef = useRef(null)
  const [summary, setSummary] = useState(null)
  const [reasoning, setReasoning] = useState(null)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [dragging, setDragging] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const [{ data: dash }, { data: reasoningData }] = await Promise.all([
        getDashboardSummary(),
        getReasoning(),
      ])
      setSummary(dash)
      setReasoning(reasoningData)
    } catch {
      setSummary(null)
      setReasoning(null)
      setMessage('Backend offline. Start the API server and refresh the dashboard.')
    }
  }, [])

  useEffect(() => {
    let active = true
    const load = async () => {
      await refresh()
      if (!active) return
    }
    load()
    return () => {
      active = false
    }
  }, [refresh])

  const bi = summary?.business_impact || {}
  const sem = summary?.semantic_intelligence || {}
  const dist = sem.confidence_distribution || {}
  const confBreakdown = summary?.confidence_breakdown || {}
  const exec = summary?.executive_summary || {}
  const stack = summary?.stack || {}
  const dep = summary?.dependency_overview || {}
  const depBreak = dep.breakdown || {}

  const metricCards = useMemo(
    () => [
      { label: 'Programs', value: bi.programs, icon: '</>', tone: 'blue', change: 'Analyzed inventory' },
      { label: 'Dependencies', value: bi.dependencies, icon: '↗', tone: 'green', change: 'Call & data links' },
      { label: 'Business Rules', value: bi.rules, icon: '◇', tone: 'purple', change: 'Extracted logic' },
      { label: 'Semantic Entities', value: sem.semantic_entities, icon: '⌁', tone: 'teal', change: 'Corpus identifiers' },
      {
        label: 'QML Resolutions',
        value: sem.qml_assisted_resolutions,
        icon: '◎',
        tone: 'orange',
        change: sem.qml_avg_confidence_gain_pct
          ? `+${sem.qml_avg_confidence_gain_pct}% avg gain`
          : 'Selective routing',
      },
      {
        label: 'Risk Score',
        value: percent(summary?.risk_score || 0),
        icon: '!',
        tone: 'red',
        change: (summary?.risk_score || 0) > 60 ? 'Elevated' : 'Monitored',
      },
    ],
    [bi, sem, summary?.risk_score],
  )
  const explainabilityCards = useMemo(
    () => [
      {
        label: 'Most Ambiguous Entity',
        value: sem.most_ambiguous_entity?.name || '—',
        change: sem.most_ambiguous_entity?.ambiguity_score != null
          ? `${(sem.most_ambiguous_entity.ambiguity_score * 100).toFixed(1)}% ambiguity`
          : 'No workspace',
      },
      {
        label: 'Highest Confidence Entity',
        value: sem.highest_confidence_entity?.name || '—',
        change: sem.highest_confidence_entity?.confidence != null
          ? `${(sem.highest_confidence_entity.confidence * 100).toFixed(1)}% confidence`
          : 'No workspace',
      },
      {
        label: 'QML Trigger Rate',
        value: `${sem.qml_trigger_rate_pct || 0}%`,
        change: 'Ambiguous fields routed',
      },
      {
        label: 'Average Ambiguity Score',
        value: `${((sem.avg_ambiguity_score || 0) * 100).toFixed(1)}%`,
        change: 'Across semantic entities',
      },
      {
        label: 'Average Confidence Gain',
        value: `+${sem.qml_avg_confidence_gain_pct || 0}%`,
        change: 'After QML resolution',
      },
    ],
    [sem],
  )

  const handleClear = useCallback(async () => {
    setLoading(true)
    try {
      await clearWorkspace()
      await refresh()
      setMessage('Workspace cleared.')
    } catch {
      setMessage('Failed to clear workspace.')
    } finally {
      setLoading(false)
    }
  }, [refresh])

  const processFiles = async (fileList) => {
    const files = Array.from(fileList || []).filter((f) => f?.size > 0)
    const uploadCount = files.length
    if (!uploadCount) {
      setMessage('No COBOL files selected. Choose .cob, .cbl, .cpy, or .copy files.')
      return
    }
    setLoading(true)
    setMessage('')
    try {
      let ingestResult
      if (uploadCount === 1) {
        const { data } = await uploadFile(files[0], true)
        ingestResult = data
      } else {
        const { data } = await uploadBatch(files, true)
        ingestResult = data
      }
      await refresh()
      const programs = ingestResult?.programs_parsed
      setMessage(
        `Ingested ${uploadCount} file${uploadCount > 1 ? 's' : ''}` +
          (programs != null ? ` · ${programs} program${programs === 1 ? '' : 's'}` : '') +
          '.',
      )
    } catch {
      setMessage('Analysis failed. Check the COBOL file format and try again.')
    } finally {
      setLoading(false)
    }
  }

  const stackItems = [
    { label: 'Neo4j', ok: stack.neo4j },
    { label: 'Milvus', ok: stack.milvus },
    { label: 'HF', ok: Boolean(stack.hf_embed_mode) },
    { label: 'QML', ok: stack.qml && stack.qml_backend !== 'classical-fallback' },
  ]

  return (
    <div className="dashboard-screen">
      <header className="dashboard-topbar">
        <div>
          <h1>Dashboard</h1>
          <p className="dashboard-subtitle">Business impact, semantic intelligence, and modernization readiness</p>
        </div>
        <button type="button" className="icon-button" aria-label="Clear workspace" onClick={handleClear} disabled={loading}>
          ⌫
        </button>
      </header>

      {message && <div className="dashboard-alert">{message}</div>}

      <section className="upload-workbench dashboard-upload-panel">
        <div>
          <h3>{loading ? 'Analyzing workspace...' : 'Ingest COBOL source'}</h3>
          <p>Upload programs and copybooks to refresh semantic, QML, and dependency analysis.</p>
        </div>
        <div
          className={`drop-target ${dragging ? 'dragging' : ''}`}
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            processFiles(e.dataTransfer.files)
          }}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click()
          }}
        >
          <strong>Drop COBOL source</strong>
          <span>.cob, .cbl, .cpy, .copy</span>
        </div>
        <button type="button" className="btn primary upload-btn" disabled={loading} onClick={() => fileInputRef.current?.click()}>
          Ingest COBOL
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".cob,.cbl,.cpy,.copy"
          multiple
          onChange={(e) => {
            processFiles(e.target.files)
            e.target.value = ''
          }}
          hidden
        />
      </section>

      <section className="dashboard-metrics dashboard-metrics-6">
        {metricCards.map((card) => (
          <article className="dashboard-metric-card" key={card.label}>
            <span className={`metric-orb ${card.tone}`}>{card.icon}</span>
            <div>
              <p>{card.label}</p>
              <strong>{typeof card.value === 'number' ? compactNumber(card.value) : card.value}</strong>
              <small>{card.change}</small>
            </div>
          </article>
        ))}
      </section>
      <section className="dashboard-metrics dashboard-explainability-metrics">
        {explainabilityCards.map((card) => (
          <article className="dashboard-metric-card compact" key={card.label}>
            <div>
              <p>{card.label}</p>
              <strong>{card.value}</strong>
              <small>{card.change}</small>
            </div>
          </article>
        ))}
      </section>

      <section className="dashboard-main-grid dashboard-main-grid-4">
        <article className="dashboard-panel executive-summary-panel">
          <div className="panel-heading">
            <h2>Executive Summary</h2>
          </div>
          <ul className="executive-stats stat-rows">
            <li><span className="stat-label">Programs</span><strong className="stat-value">{compactNumber(exec.programs)}</strong></li>
            <li><span className="stat-label">Dependencies</span><strong className="stat-value">{compactNumber(exec.dependencies)}</strong></li>
            <li><span className="stat-label">Business Rules</span><strong className="stat-value">{compactNumber(exec.business_rules)}</strong></li>
            <li><span className="stat-label">High Risk Modules</span><strong className="stat-value red">{compactNumber(exec.high_risk_modules)}</strong></li>
          </ul>
          {exec.recommended_services?.length > 0 && (
            <div className="recommended-services">
              <p>Recommended services</p>
              <div className="service-chips">
                {exec.recommended_services.map((s) => (
                  <span key={s} className="service-chip">{s}</span>
                ))}
              </div>
            </div>
          )}
        </article>

        <article className="dashboard-panel semantic-intelligence-panel">
          <div className="panel-heading">
            <h2>Semantic Intelligence Summary</h2>
          </div>
          <ul className="semantic-intel-grid stat-rows">
            <li><span className="stat-label">Semantic Entities</span><strong className="stat-value">{compactNumber(sem.semantic_entities)}</strong></li>
            <li><span className="stat-label">Ambiguous Entities</span><strong className="stat-value orange">{compactNumber(sem.ambiguous_entities)}</strong></li>
            <li><span className="stat-label">Resolved by AI</span><strong className="stat-value green">{compactNumber(sem.resolved_by_ai)}</strong></li>
            <li><span className="stat-label">Resolved by QML</span><strong className="stat-value teal">{compactNumber(sem.resolved_by_qml)}</strong></li>
            <li className="span-2"><span className="stat-label">Confidence Average</span><strong className="stat-value">{pctDisplay(sem.confidence_average)}</strong></li>
          </ul>
        </article>

        <article className="dashboard-panel qml-impact-panel">
          <div className="panel-heading">
            <h2>QML Impact</h2>
          </div>
          <div className="qml-impact-stats">
            <div>
              <p>QML-Assisted Resolutions</p>
              <strong className="qml-big">{compactNumber(sem.qml_assisted_resolutions)}</strong>
            </div>
            <div>
              <p>Average Confidence Gain</p>
              <strong className="gain">+{sem.qml_avg_confidence_gain_pct || 0}%</strong>
            </div>
          </div>
          <p className="muted-copy qml-hint">
            QML runs only when embeddings and graph signals leave meanings competing.
          </p>
        </article>

        <article className="dashboard-panel confidence-breakdown-panel">
          <div className="panel-heading">
            <h2>Confidence Engine</h2>
          </div>
          <div className="confidence-bars">
            {[
              ['Embedding Signal', confBreakdown.embedding_pct, 'blue'],
              ['Graph Signal', confBreakdown.graph_pct, 'purple'],
              ['Context Signal', confBreakdown.context_pct, 'green'],
            ].map(([label, val, tone]) => (
              <div className="confidence-bar-row" key={label}>
                <span>{label}</span>
                <div className="confidence-bar-track">
                  <i className={tone} style={{ width: `${val || 0}%` }} />
                </div>
                <strong>{val || 0}%</strong>
              </div>
            ))}
          </div>
        </article>
      </section>

      <section className="dashboard-main-grid dashboard-main-grid-3">
        <article className="dashboard-panel dependency-overview">
          <div className="panel-heading">
            <h2>Dependency Overview</h2>
          </div>
          <div className="donut-wrap">
            <div className="donut-chart">
              <strong>{compactNumber(dep.total)}</strong>
              <span>Total Dependencies</span>
            </div>
            <ul className="dependency-legend">
              {[
                ['Program Calls', depBreak.program_calls, 'blue'],
                ['Data Access', depBreak.data_access, 'purple'],
                ['Copybook Usage', depBreak.copybook_usage, 'orange'],
                ['External Calls', depBreak.external_calls, 'green'],
              ].map(([label, value, tone]) => (
                <li key={label}>
                  <i className={tone} />
                  <span>{label}</span>
                  <strong>{compactNumber(value)}</strong>
                </li>
              ))}
            </ul>
          </div>
          <a href="/graph">View all dependencies →</a>
        </article>

        <article className="dashboard-panel confidence-distribution-panel">
          <div className="panel-heading">
            <h2>Confidence Distribution</h2>
          </div>
          <ul className="confidence-dist-list">
            <li>
              <span>High Confidence</span>
              <div className="dist-bar"><i className="green" style={{ width: `${dist.high_pct || 0}%` }} /></div>
              <strong>{dist.high_pct || 0}%</strong>
            </li>
            <li>
              <span>Medium Confidence</span>
              <div className="dist-bar"><i className="orange" style={{ width: `${dist.medium_pct || 0}%` }} /></div>
              <strong>{dist.medium_pct || 0}%</strong>
            </li>
            <li>
              <span>Low Confidence</span>
              <div className="dist-bar"><i className="red" style={{ width: `${dist.low_pct || 0}%` }} /></div>
              <strong>{dist.low_pct || 0}%</strong>
            </li>
          </ul>
        </article>

        <article className="dashboard-panel business-impact-panel">
          <div className="panel-heading">
            <h2>Business Impact</h2>
          </div>
          <ul className="business-impact-grid stat-rows">
            <li><span className="stat-label">Programs</span><strong className="stat-value">{compactNumber(bi.programs)}</strong></li>
            <li><span className="stat-label">Copybooks</span><strong className="stat-value">{compactNumber(bi.copybooks)}</strong></li>
            <li><span className="stat-label">Rules</span><strong className="stat-value">{compactNumber(bi.rules)}</strong></li>
            <li><span className="stat-label">Dependencies</span><strong className="stat-value">{compactNumber(bi.dependencies)}</strong></li>
          </ul>
        </article>
      </section>

      <section className="dashboard-lower-grid">
        <article className="dashboard-panel">
          <div className="panel-heading">
            <h2>Most Connected Programs</h2>
          </div>
          <ul className="dense-list">
            {(summary?.top_connected_programs || []).length ? (
              summary.top_connected_programs.map((row, index) => (
                <li key={row.name}>
                  <i className={palette[index % palette.length]}>{index + 1}</i>
                  <span>{row.name}</span>
                  <strong>{row.links} links</strong>
                </li>
              ))
            ) : (
              <li className="muted-copy">Upload COBOL to map program coupling.</li>
            )}
          </ul>
          <a href="/graph">Open graph explorer →</a>
        </article>

        <article className="dashboard-panel">
          <div className="panel-heading">
            <h2>Semantic Redundancy Findings</h2>
          </div>
          <ul className="redundancy-list">
            {(summary?.semantic_redundancy || []).length ? (
              summary.semantic_redundancy.map((item) => (
                <li key={`${item.a}-${item.b}`}>
                  <strong>{item.a} ≈ {item.b}</strong>
                  <span>Confidence: {item.confidence_pct}%</span>
                  <small>{item.note}</small>
                </li>
              ))
            ) : (
              <li className="muted-copy">No near-duplicate concepts detected yet (≥88% embedding similarity).</li>
            )}
          </ul>
          <a href="/semantic">Semantic lab →</a>
        </article>

        <article className="dashboard-panel">
          <div className="panel-heading">
            <h2>Modernization Opportunities</h2>
          </div>
          <ul className="opportunity-list">
            {(reasoning?.modernization || []).slice(0, 4).map((item) => (
              <li key={item.program}>
                <div>
                  <strong>{item.program}</strong>
                  <span>{item.reason || item.suggestion}</span>
                </div>
                <b className={item.priority}>{item.priority}</b>
              </li>
            ))}
            {!reasoning?.modernization?.length && <li className="muted-copy">No opportunities yet.</li>}
          </ul>
          <a href="/reasoning">View all opportunities →</a>
        </article>

        <article className="dashboard-panel">
          <div className="panel-heading">
            <h2>Recent Business Rules</h2>
          </div>
          <ul className="rule-list">
            {(reasoning?.hidden_rules || []).slice(0, 5).map((rule, index) => (
              <li key={`${rule.file}-${rule.line}-${index}`}>
                <span>{rule.rule_type}</span>
                <strong>
                  {rule.confidence != null
                    ? `${Math.round(Number(rule.confidence) <= 1 ? rule.confidence * 100 : rule.confidence)}%`
                    : '—'}
                </strong>
              </li>
            ))}
            {!reasoning?.hidden_rules?.length && <li className="muted-copy">No rules discovered yet.</li>}
          </ul>
          <a href="/reasoning">View all rules →</a>
        </article>

        <article className="dashboard-panel">
          <div className="panel-heading">
            <h2>Recent Analysis Activity</h2>
          </div>
          <ul className="activity-list">
            <li><i className="green">✓</i><span>COBOL codebase scan</span><strong>{summary?.file_count || 0} files</strong></li>
            <li><i className="blue">⌁</i><span>Semantic entities indexed</span><strong>{compactNumber(sem.semantic_entities)}</strong></li>
            <li><i className="teal">◎</i><span>QML-assisted resolutions</span><strong>{compactNumber(sem.qml_assisted_resolutions)}</strong></li>
            <li><i className="purple">◇</i><span>Business rules extracted</span><strong>{compactNumber(bi.rules)}</strong></li>
            <li><i className="orange">↗</i><span>Dependency analysis</span><strong>{compactNumber(bi.dependencies)} links</strong></li>
          </ul>
        </article>
      </section>

      <footer className="dashboard-footer dashboard-footer-stack">
        <span>Last ingest: {summary?.last_ingest ? new Date(summary.last_ingest).toLocaleString() : 'Not yet run'}</span>
        <div className="stack-status-row">
          {stackItems.map(({ label, ok }) => (
            <span key={label} className={ok ? 'stack-pill online' : 'stack-pill offline'}>
              {label} {ok ? 'Active' : label === 'Neo4j' || label === 'Milvus' ? 'Offline' : 'Pending'}
            </span>
          ))}
          {stack.qml_backend && <span className="stack-pill muted">QML backend: {stack.qml_backend}</span>}
        </div>
      </footer>
    </div>
  )
}
