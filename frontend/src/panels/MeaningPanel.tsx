import { BookMarked, ExternalLink } from "lucide-react";

import type { AgentResponse } from "../api/types";

export function MeaningPanel({ response }: { response: AgentResponse }) {
  if (!response.meaning.length) {
    return <div className="panel-empty">No governed ontology references were attached to this response.</div>;
  }
  return (
    <div className="panel-stack">
      {response.meaning.map((meaning) => (
        <section className="meaning-entry" key={meaning.iri}>
          <div className="entry-icon"><BookMarked size={16} /></div>
          <div>
            <div className="entry-heading">
              <strong>{meaning.name}</strong>
              <span>{meaning.node_type}</span>
            </div>
            <p>Matched “{meaning.matched_term}”</p>
            <div className="iri">
              <span>{meaning.iri}</span>
              <ExternalLink size={13} />
            </div>
            {meaning.version && <small>Ontology version {meaning.version}</small>}
          </div>
        </section>
      ))}
      {response.disclosures.length > 0 && (
        <section className="panel-section">
          <h3>Business assumptions</h3>
          {response.disclosures.map((item) => <p key={item}>{item}</p>)}
        </section>
      )}
    </div>
  );
}
