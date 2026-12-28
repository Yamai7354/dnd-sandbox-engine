import React from 'react';

export default function EcologyInspector({ecology}) {
  if (!ecology) return null;
  return <section className="diag-card">
    <h3>Creature ecology &amp; individual minds</h3>
    <p className="intel-note">Population totals include materialized individuals, not additional spawns. Anonymous members have no individual cognition profile. Retreated members remain alive and counted.</p>
    <div className="arch-scope">
      <span>{ecology.total} living members</span><span>{ecology.anonymous} anonymous</span><span>{ecology.linked} linked</span><span>{ecology.retired?.length || 0} retired</span><span>Hour {ecology.last_interval} processed</span>
    </div>
    {ecology.orphan_ids?.length>0 && <p className="arch-warning">Unlinked individuals: {ecology.orphan_ids.join(", ")}. Governed decisions withheld.</p>}
    {ecology.populations?.length ? <div className="arch-comparison-scroll">
      <table className="diag-table"><thead><tr><th>Species / habitat</th><th>Population</th><th>Food</th><th>Linked individuals</th></tr></thead><tbody>
      {ecology.populations.map(p=><tr key={p.key}>
        <td><strong>{p.species}</strong><small>{p.location} · {p.cognition_kind}</small></td>
        <td>{p.count}/{p.capacity ?? '?'}<small>{p.anonymous} anonymous / {p.linked} linked</small>{p.phantom_ids>0 && <small className="arch-warning">{p.phantom_ids} legacy ID(s) awaiting reconciliation</small>}</td>
        <td><progress max={10} value={p.food}/><small>{p.food}/10 · {p.behavior}</small></td>
        <td>{p.individuals.length ? p.individuals.map(a=><div key={a.id} className="ecology-individual">
          <strong>{a.name} · {a.state}</strong><small>{a.id} · HP {a.hp}/{a.max_hp} · {a.action}</small>
          {a.mind ? <small>{a.mind.kind} · {a.mind.tier} · {a.mind.beliefs} beliefs · {a.mind.experiences} experiences</small> : <small>No persisted cognition profile</small>}
          </div>) : <small>No materialized members</small>}</td>
      </tr>)}
      </tbody></table>
    </div> : <p className="diag-empty">No species populations recorded in this world.</p>}
    {ecology.retired?.length>0 && <details><summary>Retired individuals ({ecology.retired.length})</summary>
      {ecology.retired.map(a=><div className="intel-list" key={a.id}><strong>{a.name}</strong><small>{a.id} · {a.state} · {a.mind ? a.mind.beliefs+' retained beliefs' : 'no persisted profile'}</small></div>)}
    </details>}
  </section>;
}
