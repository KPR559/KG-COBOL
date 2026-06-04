import { useEffect, useMemo, useState } from 'react'
import {
  getEntities,
  getImpact,
  getNeighbors,
  getSemantic,
  searchSemantic,
} from '../api/client'
import SemanticPanel from '../components/SemanticPanel'

const filters = [
  { id: 'all', label: 'All' },
  { id: 'program', label: 'Program name' },
  { id: 'variable', label: 'Variable' },
  { id: 'copybook', label: 'Copybook' },
  { id: 'business', label: 'Business entity' },
]

export default function Discovery() {
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [entities, setEntities] = useState([])
  const [semanticResults, setSemanticResults] = useState([])
  const [selected, setSelected] = useState(null)
  const [neighbors, setNeighbors] = useState(null)
  const [semantic, setSemantic] = useState(null)
  const [impact, setImpact] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    getEntities()
      .then(({ data }) => setEntities(data.entities || []))
      .catch(() => setEntities([]))
  }, [])

  const filteredEntities = useMemo(() => {
    const q = query.trim().toLowerCase()
    return entities
      .filter((entity) => {
        if (filter !== 'all' && filter !== 'business' && entity.type !== filter) return false
        if (!q) return true
        return [entity.name, entity.type, entity.source_file].some((value) =>
          String(value || '').toLowerCase().includes(q),
        )
      })
      .slice(0, 40)
  }, [entities, filter, query])

  const businessEntities = useMemo(() => {
    const counts = new Map()
    entities.forEach((entity) => {
      const first = entity.name?.split(/[-_]/)[0]
      if (first && first.length > 1) counts.set(first, (counts.get(first) || 0) + 1)
    })
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12)
  }, [entities])

  const runSearch = async () => {
    const term = query.trim()
    if (!term) return
    setLoading(true)
    try {
      const { data } = await searchSemantic(term)
      setSemanticResults(data.results || [])
    } catch {
      setSemanticResults([])
    } finally {
      setLoading(false)
    }
  }

  const selectEntity = async (entity) => {
    setSelected(entity)
    setNeighbors(null)
    setSemantic(null)
    setImpact(null)
    try {
      const [{ data: neighborData }, semanticResponse, impactResponse] = await Promise.all([
        getNeighbors(entity.name),
        getSemantic(entity.name).catch(() => ({ data: null })),
        getImpact({ entity_name: entity.name, context: {} }).catch(() => ({ data: null })),
      ])
      setNeighbors(neighborData)
      setSemantic(semanticResponse.data)
      setImpact(impactResponse.data)
    } catch {
      setNeighbors(null)
    }
  }

  return (
    <div className="page discovery-page">
      <header className="page-header compact">
        <div>
          <h1>Search and discovery</h1>
          <p className="subtitle">
            Find programs, variables, and copybooks in your workspace. Run semantic search and inspect
            impact for any entity.
          </p>
        </div>
      </header>

      <section className="discovery-search">
        <div className="search-row">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') runSearch()
            }}
            placeholder="Search CUST-STAT-CD, LOAN-PROC, CUSTOMER, ACCOUNT..."
          />
          <button type="button" className="btn primary" onClick={runSearch} disabled={loading}>
            Search
          </button>
        </div>
        <div className="filter-row">
          {filters.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`preset-btn ${filter === item.id ? 'active' : ''}`}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </section>

      <div className="discovery-grid">
        <section className="analysis-panel">
          <div className="panel-title-row">
            <h3>Search Results</h3>
            <span>{filteredEntities.length} entities</span>
          </div>
          <div className="result-list">
            {filteredEntities.map((entity) => (
              <button
                type="button"
                key={entity.id}
                className={`result-row ${selected?.id === entity.id ? 'active' : ''}`}
                onClick={() => selectEntity(entity)}
              >
                <strong>{entity.name}</strong>
                <span>{entity.type}</span>
                <small>{entity.source_file || 'workspace'}</small>
              </button>
            ))}
            {!filteredEntities.length && <p className="muted-copy">No matching entities found.</p>}
          </div>
        </section>

        <section className="analysis-panel">
          <div className="panel-title-row">
            <h3>Business Entities</h3>
            <span>domain terms</span>
          </div>
          <div className="domain-chip-grid">
            {businessEntities.map(([name, count]) => (
              <button
                type="button"
                key={name}
                onClick={() => {
                  setQuery(name)
                  setFilter('business')
                }}
              >
                <strong>{name}</strong>
                <span>{count}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="analysis-panel">
          <div className="panel-title-row">
            <h3>Similar Business Concepts</h3>
            <span>semantic search</span>
          </div>
          <ul className="semantic-result-list">
            {semanticResults.map((result) => (
              <li key={result.entity_id}>
                <strong>{result.label}</strong>
                <span>{(result.similarity * 100).toFixed(1)} score</span>
              </li>
            ))}
            {!semanticResults.length && <li className="muted-copy">Run a search to compare concepts.</li>}
          </ul>
        </section>

        <section className="analysis-panel">
          <div className="panel-title-row">
            <h3>Upstream / Downstream Impact</h3>
            <span>{neighbors?.neighbors?.length || 0} links</span>
          </div>
          {selected ? (
            <ul className="neighbor-list">
              {(neighbors?.neighbors || []).slice(0, 10).map((item) => (
                <li key={`${item.id}-${item.direction}`}>
                  <span>{item.direction}</span>
                  <strong>{item.name}</strong>
                  <small>{item.relation}</small>
                </li>
              ))}
              {!neighbors?.neighbors?.length && <li className="muted-copy">No direct neighbors found.</li>}
            </ul>
          ) : (
            <p className="muted-copy">Select an entity to inspect call hierarchy and data flow relationships.</p>
          )}
        </section>
      </div>

      <div className="semantic-detail-grid">
        <SemanticPanel state={semantic} title="Contextual Meaning Suggestions" />
        <section className="analysis-panel">
          <div className="panel-title-row">
            <h3>Hidden Relationships Discovered</h3>
            <span>{impact?.affected_programs?.length || 0} programs</span>
          </div>
          {impact ? (
            <>
              <ul className="signal-list">
                {(impact.affected_programs || []).map((program) => (
                  <li key={program}>{program}</li>
                ))}
              </ul>
              <ol className="reasoning-list">
                {(impact.reasoning || []).map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ol>
            </>
          ) : (
            <p className="muted-copy">Select a result to reveal hidden relationship evidence.</p>
          )}
        </section>
      </div>
    </div>
  )
}
