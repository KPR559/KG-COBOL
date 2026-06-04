export default function SemanticPanel({ state, title = 'Semantic State' }) {
  if (!state) return null

  const isSuperposition = !state.collapsed
    const breakdown = state.confidence_breakdown
    const preQml = state.pre_qml_meanings?.length ? state.pre_qml_meanings : state.meanings
    const postQml = state.post_qml_meanings?.length ? state.post_qml_meanings : state.meanings
    const gainPct = ((state.confidence_gain || 0) * 100).toFixed(1)
    const qmlUsed = Boolean(state.qml_applied)
    const timelineSteps = [
        'Field Selected',
        'Candidate Meanings Generated',
        'Confidence Engine Evaluated',
        'Ambiguity Detected',
        breakdown?.qml_recommended ? 'QML Routed' : 'QML Not Routed',
        qmlUsed ? 'QML Classified' : 'Classical Resolution',
        'Final Semantic Resolution',
    ]

    return (
        <div className={isSuperposition ? 'quantum-superposition-card' : 'card'}>
            {isSuperposition && <div className="quantum-wave-bg" />}
            <div className="semantic-panel">
                <div className="panel-header">
                    <h3>{title}</h3>
                    <div className="badges-row">
                        <span className={`badge ${state.collapsed ? 'collapsed' : 'superposition'}`}>
                            {state.collapsed ? 'Collapsed' : 'Superposition'}
                        </span>
                        {state.confidence != null && (
                            <span className="badge confidence" title="Hybrid embedding + graph + context confidence">
                                {(state.confidence * 100).toFixed(0)}% confidence
                            </span>
                        )}
                        {state.ambiguous && (
                            <span className="badge ambiguous" title="Competing meanings detected">
                                Ambiguous
                            </span>
                        )}
                        {state.qml_applied && (
                            <span className="badge qml" title="QML embedding-similarity classifier applied">
                                QML classified
                            </span>
                        )}
                    </div>
                </div>

                <p className="entity-name">{state.entity_name}</p>

                {state.dominant && (
                    <p className="dominant">
                        Dominant meaning: <strong>{state.dominant}</strong>
                    </p>
                )}

                {breakdown && (
                    <div className="confidence-breakdown">
                        <p className="confidence-breakdown-title">Confidence signals</p>
                        <ul className="confidence-signal-list">
                            <li>
                                <span>Embedding</span>
                                <div className="signal-bar">
                                    <i style={{ width: `${(breakdown.embedding_similarity * 100).toFixed(0)}%` }} />
                                </div>
                                <strong>{(breakdown.embedding_similarity * 100).toFixed(0)}%</strong>
                            </li>
                            <li>
                                <span>Graph neighborhood</span>
                                <div className="signal-bar">
                                    <i style={{ width: `${(breakdown.graph_similarity * 100).toFixed(0)}%` }} />
                                </div>
                                <strong>{(breakdown.graph_similarity * 100).toFixed(0)}%</strong>
                            </li>
                            <li>
                                <span>Context</span>
                                <div className="signal-bar">
                                    <i style={{ width: `${(breakdown.context_similarity * 100).toFixed(0)}%` }} />
                                </div>
                                <strong>{(breakdown.context_similarity * 100).toFixed(0)}%</strong>
                            </li>
                            {breakdown.level88_evidence_count > 0 && (
                                <li>
                                    <span>Level 88</span>
                                    <div className="signal-bar">
                                        <i style={{ width: `${(breakdown.level88_similarity * 100).toFixed(0)}%` }} />
                                    </div>
                                    <strong>{(breakdown.level88_similarity * 100).toFixed(0)}%</strong>
                                </li>
                            )}
                        </ul>
                        {breakdown.qml_reason && (
                            <p className="muted-copy qml-route-hint">
                                QML route: {breakdown.qml_recommended ? 'yes' : 'no'} ({breakdown.qml_reason})
                            </p>
                        )}
                    </div>
                )}

                {state.level88_conditions && state.level88_conditions.length > 0 && (
                    <div className="qml-decision-panel">
                        <h4>Level 88 Evidence</h4>
                        <ul className="dense-list" style={{ marginBottom: '0.6rem' }}>
                            {state.level88_conditions.map((cond) => (
                                <li key={cond} style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span>{cond}</span>
                                </li>
                            ))}
                        </ul>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.8rem', borderTop: '1px solid var(--dashboard-line)', paddingTop: '0.6rem' }}>
                            <div>
                                <strong>Evidence Count:</strong>
                                <div style={{ color: '#fff', fontSize: '1rem', fontWeight: '700', marginTop: '0.2rem' }}>
                                    {state.level88_conditions.length}
                                </div>
                            </div>
                            {state.level88_boosts && Object.keys(state.level88_boosts).length > 0 && (
                                <div>
                                    <strong>Boost Applied:</strong>
                                    <ul className="dense-list" style={{ marginTop: '0.2rem' }}>
                                        {Object.entries(state.level88_boosts).map(([cat, val]) => (
                                            <li key={cat} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem' }}>
                                                <span style={{ textTransform: 'capitalize' }}>{cat}</span>
                                                <strong style={{ color: 'var(--dashboard-green)' }}>+{val.toFixed(2)}</strong>
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}
                        </div>
                    </div>
                )}

        {qmlUsed && (
          <div className="qml-compare-grid">
            <div className="qml-compare-card">
              <h4>Before QML</h4>
              <ul>
                {preQml.map((m) => (
                  <li key={`pre-${m.label}`}>
                    <span>{m.label}</span>
                    <strong>{(m.probability * 100).toFixed(1)}%</strong>
                  </li>
                ))}
              </ul>
              <p className="muted-copy">Confidence: {((state.confidence_before_qml || 0) * 100).toFixed(1)}%</p>
            </div>
            <div className="qml-compare-card">
              <h4>After QML</h4>
              <ul>
                {postQml.map((m) => (
                  <li key={`post-${m.label}`}>
                    <span>{m.label}</span>
                    <strong>{(m.probability * 100).toFixed(1)}%</strong>
                  </li>
                ))}
              </ul>
              <p className="muted-copy">Confidence: {((state.confidence_after_qml || 0) * 100).toFixed(1)}%</p>
              <p className="qml-gain">Confidence Gain: +{gainPct}%</p>
            </div>
          </div>
        )}

        {breakdown && (
          <div className="qml-decision-panel">
            <h4>Why QML Was Used</h4>
            <ul className="dense-list">
              <li>
                <span>Ambiguity Score</span>
                <strong>{(breakdown.ambiguity_score * 100).toFixed(2)}%</strong>
              </li>
              <li>
                <span>Entropy</span>
                <strong>{(breakdown.meaning_entropy * 100).toFixed(2)}%</strong>
              </li>
              <li>
                <span>Probability Gap</span>
                <strong>{(breakdown.top_probability_gap * 100).toFixed(2)}%</strong>
              </li>
              <li>
                <span>Routing Decision</span>
                <strong>{breakdown.qml_reason || 'n/a'}</strong>
              </li>
              <li>
                <span>QML Recommended</span>
                <strong>{breakdown.qml_recommended ? 'yes' : 'no'}</strong>
              </li>
            </ul>
          </div>
        )}

        <div className="resolution-timeline">
          <h4>Semantic Resolution Timeline</h4>
          <ol className="reasoning-list">
            {timelineSteps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>

        <div className="business-impact-summary">
          <h4>Business Impact</h4>
          <p><strong>Field:</strong> {state.entity_name}</p>
          <p><strong>Possible interpretations:</strong> {state.meanings?.map((m) => m.label).join(', ')}</p>
          <p><strong>Risk:</strong> Incorrect modernization may map this field incorrectly.</p>
          <p><strong>{qmlUsed ? 'QML Resolution' : 'Final Resolution'}:</strong> {state.dominant || 'Unknown'}</p>
        </div>

        <ul className="meaning-list">
          {state.meanings?.map((m) => (
            <li key={m.label}>
              <div className="meaning-row">
                <span>{m.label}</span>
                <span className="pct">{(m.probability * 100).toFixed(1)}%</span>
              </div>
              <div className="prob-bar">
                <div
                  className="prob-fill"
                  style={{
                    width: `${m.probability * 100}%`,
                    background: state.collapsed
                      ? 'linear-gradient(90deg, #10b981, #059669)'
                      : 'linear-gradient(90deg, #8b5cf6, #0ea5e9)',
                  }}
                />
              </div>
              <span className="category-tag">{m.category}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
