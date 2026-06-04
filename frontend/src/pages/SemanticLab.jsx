import { useCallback, useEffect, useState } from 'react'
import SemanticPanel from '../components/SemanticPanel'
import {
  getSemantic,
  resolveSemantic,
  getImpact,
  getVariables,
  getContextPresets,
} from '../api/client'

export default function SemanticLab() {
  const [variables, setVariables] = useState([])
  const [field, setField] = useState('')
  const [presets, setPresets] = useState([
    { label: 'No context (superposition)', context: {}, program_lines: [] },
  ])
  const [baseState, setBaseState] = useState(null)
  const [state, setState] = useState(null)
  const [impact, setImpact] = useState(null)
  const [preset, setPreset] = useState(0)

  useEffect(() => {
    let active = true

    const load = async () => {
      try {
        const { data } = await getVariables()
        if (!active) return
        const vars = data.variables || []
        setVariables(vars)
        if (vars.length) setField((current) => current || vars[0].name)
      } catch {
        if (active) setVariables([])
      }
    }

    load()

    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!field) return
    getContextPresets(field)
      .then(({ data }) => {
        setPresets(
          data.presets?.length
            ? data.presets
            : [{ label: 'No context (superposition)', context: {}, program_lines: [] }],
        )
        setPreset(0)
      })
      .catch(() => {
        setPresets([
          { label: 'No context (superposition)', context: {}, program_lines: [] },
        ])
      })
  }, [field])

  const loadSemantic = useCallback(async (ctx = {}, lines = []) => {
    if (!field) return
    try {
      // First, get the raw superposition base state for comparison
      const { data: baseData } = await getSemantic(field)
      setBaseState(baseData)

      // Resolve with active context
      const { data } = await resolveSemantic({
        field_name: field,
        context: ctx,
        program_lines: lines,
      })
      setState(data)
    } catch {
      const { data } = await getSemantic(field)
      setBaseState(data)
      setState(data)
    }
  }, [field])

  const runImpact = useCallback(async (ctx) => {
    if (!field) return
    try {
      const { data } = await getImpact({ entity_name: field, context: ctx })
      setImpact(data)
    } catch {
      setImpact(null)
    }
  }, [field])

  useEffect(() => {
    if (!field) return undefined
    let active = true

    const load = async () => {
      try {
        const [{ data: baseData }, { data: resolvedData }, { data: impactData }] = await Promise.all([
          getSemantic(field),
          resolveSemantic({
            field_name: field,
            context: {},
            program_lines: [],
          }),
          getImpact({ entity_name: field, context: {} }),
        ])
        if (!active) return
        setBaseState(baseData)
        setState(resolvedData)
        setImpact(impactData)
      } catch {
        if (!active) return
        try {
          const { data } = await getSemantic(field)
          if (!active) return
          setBaseState(data)
          setState(data)
        } catch {
          if (!active) return
          setBaseState(null)
          setState(null)
        }
        setImpact(null)
      }
    }

    load()

    return () => {
      active = false
    }
  }, [field])

  const applyPreset = (idx) => {
    setPreset(idx)
    const p = presets[idx] || presets[0]
    loadSemantic(p.context || {}, p.program_lines || [])
    runImpact(p.context || {})
  }

  return (
    <div className="page semantic-page">
      <header className="page-header compact">
        <div>
          <h1>Impact Analysis</h1>
          <p className="subtitle">
            Explore probable meanings for each identifier. Apply real IF and MOVE context from your source,
            with QML embedding-similarity classification when meanings stay ambiguous.
          </p>
        </div>
      </header>

      <div className="semantic-controls">
        <div className="controls-row">
          <div className="input-group">
            <label htmlFor="variable-select">Knowledge Graph Identifier</label>
            <select
              id="variable-select"
              value={field}
              onChange={(e) => setField(e.target.value)}
              disabled={!variables.length}
            >
              {!variables.length && <option value="">Load COBOL data first</option>}
              {variables.map((v) => (
                <option key={v.id} value={v.name}>
                  {v.name} ({v.connections} links)
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="input-group">
          <label>Pennylane Context Collapse Presets</label>
          <div className="preset-buttons">
            {presets.map((p, i) => (
              <button
                key={`${p.label}-${i}`}
                type="button"
                className={`preset-btn ${preset === i ? 'active' : ''}`}
                onClick={() => applyPreset(i)}
                title={p.program_lines?.[0] || 'Base uncollapsed probabilities'}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="semantic-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
          {preset > 0 ? (
            // Side by side quantum superposition collapse comparison
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
              <SemanticPanel state={baseState} title="Prior Superposition State" />
              <SemanticPanel state={state} title="Resolved Collapsed State" />
            </div>
          ) : (
            <SemanticPanel state={state} title="Quantum Superposition State" />
          )}

          {impact && (
            <div className="impact-panel">
              <h3>Impact Reasoning Network</h3>
              <p>
                <strong>Identifier Node:</strong> {impact.entity}
              </p>
              <h4>Affected Client Systems</h4>
              <ul>
                {impact.affected_systems?.length ? (
                  impact.affected_systems.map((s) => <li key={s}>{s}</li>)
                ) : (
                  <li className="muted">None affected</li>
                )}
              </ul>
              <h4>Affected Application Boundary</h4>
              <ul>
                {impact.affected_programs?.length ? (
                  impact.affected_programs.map((p) => <li key={p}>{p}</li>)
                ) : (
                  <li className="muted">None found in current graph</li>
                )}
              </ul>
            </div>
          )}
        </div>

        {impact && (
          <div className="impact-panel" style={{ height: 'fit-content' }}>
            <h3>Semantic Context Analysis</h3>
            <h4>Context Evaluation Log</h4>
            <ol className="reasoning-list">
              {impact.reasoning?.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ol>
          </div>
        )}
      </div>
    </div>
  )
}
