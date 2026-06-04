import { useCallback, useEffect, useMemo, useState } from 'react'
import { useLocation } from 'react-router-dom'
import GraphView from '../components/GraphView'
import { getGraph } from '../api/client'

const dependencyTypes = ['calls', 'performs', 'uses', 'depends', 'reads', 'writes', 'copies']

export default function GraphExplorer() {
  const location = useLocation()
  const [graph, setGraph] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [activeCommunity, setActiveCommunity] = useState(null)

  const loadGraph = useCallback(() => {
    setLoading(true)
    setError('')
    return getGraph()
      .then(({ data }) => {
        setGraph(data)
        if (!data?.nodes?.length) {
          setError('Graph is empty. Upload COBOL on the Dashboard first.')
        }
      })
      .catch((err) => {
        setGraph(null)
        const detail = err?.response?.data?.detail
        setError(
          typeof detail === 'string'
            ? detail
            : 'Could not load graph. Is the API running on port 8000?',
        )
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    loadGraph()
  }, [loadGraph, location.pathname])

  const communities = useMemo(() => graph?.stats?.communities || [], [graph])
  const modularity = graph?.stats?.modularity

  return (
    <div className="page graph-page">
      <header className="page-header compact">
        <div>
          <h1>Knowledge Graph</h1>
          <p className="subtitle">
            Interactive dependency map with Louvain community detection to group related programs,
            variables, and data entities.
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn secondary" onClick={loadGraph} disabled={loading}>
            Refresh graph
          </button>
        </div>
      </header>

      {error && !loading && <div className="dashboard-alert">{error}</div>}

      {loading ? (
        <p className="loading">Loading knowledge graph…</p>
      ) : (
        <>
          <div className="legend">
            {['program', 'variable', 'copybook', 'file', 'table'].map((type) => (
              <span key={type} className={`legend-item type-${type}`}>
                {type}
              </span>
            ))}
          </div>
          <div className="legend semantic-legend">
            <span className="legend-item semantic-high">High confidence (&gt;80%)</span>
            <span className="legend-item semantic-medium">Medium confidence (60–80%)</span>
            <span className="legend-item semantic-ambiguous">Ambiguous</span>
            <span className="legend-item semantic-qml">QML resolved</span>
          </div>

          <div className="graph-explorer-layout">
            <aside className="community-sidebar analysis-panel">
              <div className="panel-title-row">
                <h3>Communities</h3>
                <span>{communities.length} clusters</span>
              </div>
              {modularity != null && (
                <p className="community-modularity">
                  Modularity score: <strong>{modularity}</strong>
                </p>
              )}
              <p className="muted-copy">
                Click a cluster to focus it. Drag any node to rearrange the layout.
              </p>
              <div className="community-list">
                <button
                  type="button"
                  className={`community-chip ${activeCommunity == null ? 'active' : ''}`}
                  onClick={() => setActiveCommunity(null)}
                >
                  <strong>All nodes</strong>
                  <span>{graph?.stats?.nodes ?? 0}</span>
                </button>
                {communities.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className={`community-chip ${activeCommunity === c.id ? 'active' : ''}`}
                    onClick={() => setActiveCommunity(c.id)}
                  >
                    <strong>{c.label}</strong>
                    <span>{c.size} nodes</span>
                    {c.programs?.length > 0 && (
                      <small>{c.programs.slice(0, 3).join(', ')}</small>
                    )}
                  </button>
                ))}
                {!communities.length && graph?.nodes?.length > 0 && (
                  <p className="muted-copy">Single community (all nodes connected).</p>
                )}
              </div>
            </aside>

            <div className="graph-main">
              <GraphView
                graph={graph}
                highlightCommunity={activeCommunity}
                onSelectCommunity={setActiveCommunity}
              />
            </div>
          </div>

          {graph?.stats && (
            <p className="graph-stats">
              {graph.stats.nodes} nodes · {graph.stats.edges} edges · {graph.stats.programs} programs
              {graph.stats.community_count != null && ` · ${graph.stats.community_count} communities`}
            </p>
          )}

          <section className="graph-analysis-grid">
            <div className="analysis-panel">
              <div className="panel-title-row">
                <h3>Dependency breakdown</h3>
                <span>{graph?.edges?.length || 0} edges</span>
              </div>
              <div className="dependency-type-grid">
                {dependencyTypes.map((type) => (
                  <div key={type}>
                    <strong>{graph?.edges?.filter((edge) => edge.relation === type).length || 0}</strong>
                    <span>{type}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="analysis-panel">
              <div className="panel-title-row">
                <h3>Largest communities</h3>
                <span>Louvain</span>
              </div>
              <ul className="dense-list">
                {communities.slice(0, 6).map((c) => (
                  <li key={c.id}>
                    <span>{c.label}</span>
                    <strong>{c.size} nodes</strong>
                  </li>
                ))}
                {!communities.length && <li className="muted-copy">No clusters yet.</li>}
              </ul>
            </div>
            <div className="analysis-panel">
              <div className="panel-title-row">
                <h3>How to explore</h3>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
