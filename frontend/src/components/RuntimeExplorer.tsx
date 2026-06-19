import {
  BookOpen,
  Database,
  LoaderCircle,
  Network,
  Search,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { createApiClient } from "../api/client";
import type {
  OntologySummary,
  RuntimeEntity,
  RuntimeMetric,
} from "../api/types";

const api = createApiClient();

type RuntimeView = "metrics" | "entities" | "ontology";
type ExplorerItem =
  | RuntimeMetric
  | RuntimeEntity;

interface RuntimeExplorerProps {
  view: RuntimeView;
}

function shortIri(iri?: string | null): string {
  return iri?.split("/").at(-1) ?? "runtime-node";
}

function Pills({ values }: { values: string[] }) {
  if (values.length === 0) return <span className="runtime-muted">None</span>;
  return (
    <div className="runtime-pills">
      {values.map((value) => <span key={value}>{shortIri(value)}</span>)}
    </div>
  );
}

function DetailRow({ label, value }: { label: string; value: string | number | boolean }) {
  return (
    <div className="runtime-detail-row">
      <span>{label}</span>
      <strong>{String(value)}</strong>
    </div>
  );
}

function itemId(item: ExplorerItem): string {
  return item.iri;
}

function itemSubtitle(item: ExplorerItem, view: RuntimeView): string {
  if ("node_type" in item) return item.node_type;
  return view === "metrics" ? "Metric" : view === "entities" ? "Entity" : "Class";
}

function itemSearchText(item: ExplorerItem): string {
  return [
    item.name,
    item.iri,
    "aliases" in item ? item.aliases.join(" ") : undefined,
    "node_type" in item ? item.node_type : undefined,
    "rule_type" in item ? item.rule_type : undefined,
  ].filter(Boolean).join(" ").toLowerCase();
}

function MetricDetail({ metric }: { metric: RuntimeMetric }) {
  return (
    <section className="runtime-detail">
      <div className="runtime-detail-heading">
        <Database size={20} />
        <div>
          <span className="section-kicker">Metric</span>
          <h2>{metric.name}</h2>
          <code>{metric.iri}</code>
        </div>
      </div>
      <p>{metric.description ?? "No business definition is available."}</p>
      <div className="runtime-detail-grid">
        <DetailRow label="Grain" value={metric.grain} />
        <DetailRow label="Result type" value={metric.result_type} />
        <DetailRow label="Dimensionless" value={metric.supports_dimensionless ? "Allowed" : "Requires grouping"} />
        <DetailRow label="Time field" value={metric.default_time_field} />
        <DetailRow label="Expression ID" value={metric.expression_id} />
      </div>
      <div className="runtime-section"><h3>Aliases</h3><Pills values={metric.aliases} /></div>
      <div className="runtime-section"><h3>Required tables</h3><Pills values={metric.required_tables} /></div>
      <div className="runtime-section"><h3>Related dimensions</h3><Pills values={metric.related_dimensions} /></div>
    </section>
  );
}

function EntityDetail({ entity }: { entity: RuntimeEntity }) {
  return (
    <section className="runtime-detail">
      <div className="runtime-detail-heading">
        <BookOpen size={20} />
        <div>
          <span className="section-kicker">{entity.node_type}</span>
          <h2>{entity.name}</h2>
          <code>{entity.iri}</code>
        </div>
      </div>
      <p>{entity.description ?? "No business definition is available."}</p>
      <div className="runtime-detail-grid">
        <DetailRow label="Grain" value={entity.grain} />
        <DetailRow label="Mapped field" value={entity.field} />
      </div>
      <div className="runtime-section"><h3>Aliases</h3><Pills values={entity.aliases} /></div>
      <div className="runtime-section"><h3>Required tables</h3><Pills values={entity.required_tables} /></div>
      <div className="runtime-section"><h3>Governed joins</h3><Pills values={entity.joins} /></div>
    </section>
  );
}

type OntologyTab = "vocab" | "schema" | "rules";

function OntologyCard({
  title,
  label,
  iri,
  children,
}: {
  title: string;
  label: string;
  iri?: string;
  children: ReactNode;
}) {
  return (
    <details className="ontology-card">
      <summary>
        <div>
          <strong>{title}</strong>
          <span>{label}</span>
        </div>
        {iri && <code>{shortIri(iri)}</code>}
      </summary>
      <div className="ontology-card-body">{children}</div>
    </details>
  );
}

function OntologyDetail({
  ontology,
  tab,
  query,
  onSelectTab,
}: {
  ontology: OntologySummary;
  tab: OntologyTab;
  query: string;
  onSelectTab: (tab: OntologyTab) => void;
}) {
  const lower = query.trim().toLowerCase();
  const matches = (values: Array<string | undefined | null>) => {
    if (!lower) return true;
    return values.filter(Boolean).join(" ").toLowerCase().includes(lower);
  };
  const vocabulary = ontology.vocabulary.filter((item) => matches([
    item.name,
    item.iri,
    item.node_type,
    item.description,
    ...item.aliases,
    ...Object.values(item.relationships).flat(),
  ]));
  const schemaItems = [
    ...ontology.classes.map((item) => ({ ...item, kind: "Class" })),
    ...ontology.properties.map((item) => ({ ...item, kind: "Property" })),
    ...Object.entries(ontology.relationships).flatMap(([predicate, targets]) => targets.map((target) => ({
      iri: `${predicate}:${target}`,
      name: `${shortIri(predicate)} -> ${shortIri(target)}`,
      kind: "Relationship",
    }))),
    ...ontology.shapes.flatMap((shape) => shape.constraints.map((constraint) => ({
      iri: `${shape.name}:${constraint}`,
      name: `${shape.name}: ${constraint}`,
      kind: "SHACL Constraint",
    }))),
  ].filter((item) => matches([item.name, item.iri, item.kind]));
  const rules = ontology.reasoning_rules.filter((item) => matches([
    item.name,
    item.iri,
    item.rule_type,
    item.description,
  ]));
  return (
    <section className="runtime-detail ontology-detail">
      <div className="runtime-detail-heading">
        <Network size={20} />
        <div>
          <span className="section-kicker">Ontology</span>
          <h2>Vocabulary, schema, and rules</h2>
          <code>RDF/SKOS + SHACL authored model</code>
        </div>
      </div>
      <div className="ontology-tabs">
        <button className={tab === "vocab" ? "active" : ""} type="button" onClick={() => onSelectTab("vocab")}>Vocab</button>
        <button className={tab === "schema" ? "active" : ""} type="button" onClick={() => onSelectTab("schema")}>Schema</button>
        <button className={tab === "rules" ? "active" : ""} type="button" onClick={() => onSelectTab("rules")}>Rules</button>
      </div>
      {tab === "vocab" && (
        <>
          <p>Business terms, aliases, metrics, entities, dimensions, and concepts the agent can ground before planning.</p>
          <div className="ontology-grid">
            {vocabulary.map((item) => (
              <OntologyCard key={item.iri} title={item.name} label={item.node_type} iri={item.iri}>
                <p>{item.description ?? "No description."}</p>
                <div className="runtime-section"><h3>Aliases</h3><Pills values={item.aliases} /></div>
                <div className="runtime-section"><h3>Relationships</h3><Pills values={Object.entries(item.relationships).flatMap(([key, values]) => values.map((value) => `${key}: ${value}`))} /></div>
              </OntologyCard>
            ))}
          </div>
        </>
      )}
      {tab === "schema" && (
        <>
          <p>Schema is the ontology structure itself: classes, properties, relationship predicates, and SHACL constraints. It is not a list of business instances.</p>
          <div className="ontology-grid">
            {schemaItems.map((item) => (
              <OntologyCard key={item.iri} title={item.name} label={item.kind} iri={item.iri}>
                <div className="runtime-detail-grid compact">
                  <DetailRow label="Type" value={item.kind} />
                  <DetailRow label="Local name" value={item.name} />
                </div>
              </OntologyCard>
            ))}
          </div>
        </>
      )}
      {tab === "rules" && (
        <>
          <p>Calculation logic, ambiguity defaults, time policies, and concept-expansion behavior used by the agent.</p>
          <div className="ontology-grid">
            {rules.map((rule) => (
              <OntologyCard key={rule.iri} title={rule.name} label={rule.rule_type} iri={rule.iri}>
                <p>{rule.description ?? "No description."}</p>
              </OntologyCard>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

export function RuntimeExplorer({ view }: RuntimeExplorerProps) {
  const [metrics, setMetrics] = useState<RuntimeMetric[]>([]);
  const [entities, setEntities] = useState<RuntimeEntity[]>([]);
  const [ontology, setOntology] = useState<OntologySummary>();
  const [selectedId, setSelectedId] = useState<string>();
  const [query, setQuery] = useState("");
  const [ontologyTab, setOntologyTab] = useState<OntologyTab>("vocab");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();

  useEffect(() => {
    setLoading(true);
    setError(undefined);
    setSelectedId(undefined);
    const job = view === "metrics"
      ? api.metrics().then(setMetrics)
      : view === "entities"
        ? api.entities().then(setEntities)
        : api.ontology().then(setOntology);
    job.catch((reason) => {
      setError(reason instanceof Error ? reason.message : "Could not load runtime data.");
    }).finally(() => setLoading(false));
  }, [view]);

  const title = view === "metrics" ? "Metrics" : view === "entities" ? "Entities" : "Ontology";
  const icon = view === "metrics" ? <Database size={22} /> : view === "entities" ? <BookOpen size={22} /> : <Network size={22} />;
  const items = useMemo(() => {
    const lower = query.trim().toLowerCase();
    const source: ExplorerItem[] = view === "metrics"
      ? metrics
      : view === "entities" ? entities : [];
    return source.filter((item) => {
      if (!lower) return true;
      return itemSearchText(item).includes(lower);
    });
  }, [entities, metrics, query, view]);
  const selected = items.find((item) => itemId(item) === selectedId) ?? items[0];

  return (
    <section className="runtime-page">
      <header className="runtime-header">
        <div>{icon}<div><span className="section-kicker">Semantic Runtime</span><h1>{title}</h1></div></div>
        <label className="runtime-search">
          <Search size={16} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`Search ${title.toLowerCase()}`} />
        </label>
      </header>
      {error && <div className="trace-viewer-error">{error}</div>}
      {loading && <div className="runtime-loading"><LoaderCircle className="spin" size={18} />Loading governed runtime data</div>}
      {!loading && view === "ontology" && ontology && (
        <div className="runtime-body ontology-body">
          <OntologyDetail
            ontology={ontology}
            tab={ontologyTab}
            query={query}
            onSelectTab={setOntologyTab}
          />
        </div>
      )}
      {!loading && view !== "ontology" && (
        <div className="runtime-body">
          <aside className="runtime-list">
            <div className="runtime-list-heading"><strong>{title}</strong><span>{items.length}</span></div>
            {items.map((item) => {
              const id = itemId(item);
              return (
                <button key={id} type="button" className={id === (selected ? itemId(selected) : undefined) ? "active" : ""} onClick={() => setSelectedId(id)}>
                  <strong>{item.name}</strong>
                  <span>{itemSubtitle(item, view)}</span>
                  <code>{shortIri(item.iri)}</code>
                </button>
              );
            })}
          </aside>
          {view === "metrics" && selected && <MetricDetail metric={selected as RuntimeMetric} />}
          {view === "entities" && selected && <EntityDetail entity={selected as RuntimeEntity} />}
        </div>
      )}
    </section>
  );
}
