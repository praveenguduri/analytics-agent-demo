"""Read-only semantic runtime API models and helpers."""

from pydantic import BaseModel, Field
from rdflib import Graph, Literal, RDF, RDFS, SH, SKOS, URIRef

from northwind_agent.core.paths import asset_path
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.graph.repository import GraphRepository

NW = "https://example.com/northwind/"


class RuntimeMetric(BaseModel):
    iri: str
    name: str
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)
    grain: str
    result_type: str
    expression_id: str
    default_time_field: str
    supports_dimensionless: bool
    required_tables: list[str]
    required_columns: list[str]
    related_dimensions: list[str] = Field(default_factory=list)


class RuntimeEntity(BaseModel):
    iri: str
    name: str
    description: str | None = None
    node_type: str
    aliases: list[str] = Field(default_factory=list)
    grain: str
    field: str
    required_tables: list[str]
    joins: list[str] = Field(default_factory=list)


class OntologyVocabularyTerm(BaseModel):
    iri: str
    name: str
    node_type: str
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)
    relationships: dict[str, list[str]] = Field(default_factory=dict)


class OntologyClass(BaseModel):
    iri: str
    name: str


class OntologyProperty(BaseModel):
    iri: str
    name: str


class OntologyShape(BaseModel):
    name: str
    target_classes: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class OntologyRule(BaseModel):
    iri: str
    name: str
    rule_type: str
    description: str | None = None


class OntologySummary(BaseModel):
    vocabulary: list[OntologyVocabularyTerm]
    classes: list[OntologyClass]
    properties: list[OntologyProperty]
    relationships: dict[str, list[str]]
    reasoning_rules: list[OntologyRule]
    shapes: list[OntologyShape]


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _local_name(value: object) -> str:
    text = str(value)
    return text.rsplit("/", 1)[-1].rsplit("#", 1)[-1]


def _literal_values(graph: Graph, subject: URIRef, predicate: URIRef) -> list[str]:
    return [
        str(value)
        for value in graph.objects(subject, predicate)
        if isinstance(value, Literal)
    ]


def _first_literal(
    graph: Graph,
    subject: URIRef,
    predicate: URIRef,
) -> str | None:
    values = _literal_values(graph, subject, predicate)
    return values[0] if values else None


def _load_authored_ontology() -> tuple[Graph, Graph]:
    vocabulary = Graph()
    vocabulary.parse(asset_path("ontology", "vocabulary", "northwind.ttl"))
    vocabulary.parse(asset_path("ontology", "examples", "canonical_questions.ttl"))
    shapes = Graph()
    shapes.parse(asset_path("ontology", "shapes", "northwind.shacl.ttl"))
    return vocabulary, shapes


async def list_metrics(
    registry: SchemaRegistry,
    repository: GraphRepository,
) -> list[RuntimeMetric]:
    """Return governed metrics from registry mappings enriched by ontology."""

    values: list[RuntimeMetric] = []
    for iri, metric in sorted(registry.metrics.items()):
        node = await repository.get_node(iri) or {}
        values.append(
            RuntimeMetric(
                iri=iri,
                name=str(node.get("name") or iri.rsplit("/", 1)[-1]),
                description=(
                    str(node["description"])
                    if node.get("description") is not None
                    else None
                ),
                aliases=_string_list(node.get("aliases")),
                grain=metric.grain,
                result_type=metric.result_type,
                expression_id=metric.expression_id,
                default_time_field=metric.default_time_field,
                supports_dimensionless=metric.supports_dimensionless,
                required_tables=metric.required_tables,
                required_columns=metric.required_columns,
                related_dimensions=[
                    dimension_iri
                    for dimension_iri, dimension in registry.dimensions.items()
                    if set(dimension.required_tables) & set(metric.required_tables)
                    or dimension.grain == metric.grain
                ],
            )
        )
    return values


async def list_entities(
    registry: SchemaRegistry,
    repository: GraphRepository,
) -> list[RuntimeEntity]:
    """Return governed entities and dimensions from registry mappings."""

    values: list[RuntimeEntity] = []
    for iri, dimension in sorted(registry.dimensions.items()):
        node = await repository.get_node(iri) or {}
        values.append(
            RuntimeEntity(
                iri=iri,
                name=str(node.get("name") or iri.rsplit("/", 1)[-1]),
                description=(
                    str(node["description"])
                    if node.get("description") is not None
                    else None
                ),
                node_type=str(node.get("node_type") or "Dimension"),
                aliases=_string_list(node.get("aliases")),
                grain=dimension.grain,
                field=dimension.field,
                required_tables=dimension.required_tables,
                joins=dimension.joins,
            )
        )
    return values


def ontology_summary() -> OntologySummary:
    """Return authored ontology vocabulary, classes, properties, and rules."""

    graph, shapes_graph = _load_authored_ontology()
    classes = sorted(
        [
            OntologyClass(iri=str(subject), name=_local_name(subject))
            for subject in graph.subjects(RDF.type, RDFS.Class)
            if isinstance(subject, URIRef) and str(subject).startswith(NW)
        ],
        key=lambda item: item.name,
    )
    properties = sorted(
        [
            OntologyProperty(iri=str(subject), name=_local_name(subject))
            for subject in graph.subjects(RDF.type, RDF.Property)
            if isinstance(subject, URIRef) and str(subject).startswith(NW)
        ],
        key=lambda item: item.name,
    )
    relationship_predicates = [
        URIRef(f"{NW}{name}")
        for name in [
            "usesMetric",
            "measuredAt",
            "usesRule",
            "hasAmbiguityPolicy",
            "usesTimePolicy",
            "owner",
        ]
    ]
    relationship_names = {
        str(predicate): _local_name(predicate)
        for predicate in relationship_predicates
    }
    vocabulary_types = {
        f"{NW}AnalyticalConcept": "Concept",
        f"{NW}Metric": "Metric",
        f"{NW}Entity": "Entity",
        f"{NW}Dimension": "Dimension",
    }
    rule_types = {
        f"{NW}Rule": "Rule",
        f"{NW}Policy": "Policy",
        f"{NW}TimePolicy": "Time policy",
    }
    vocabulary: list[OntologyVocabularyTerm] = []
    for class_iri, node_type in vocabulary_types.items():
        for subject in graph.subjects(RDF.type, URIRef(class_iri)):
            if not isinstance(subject, URIRef):
                continue
            relationships: dict[str, list[str]] = {}
            for predicate in relationship_predicates:
                targets = [
                    _local_name(target)
                    for target in graph.objects(subject, predicate)
                    if isinstance(target, URIRef)
                ]
                if targets:
                    relationships[relationship_names[str(predicate)]] = sorted(targets)
            vocabulary.append(
                OntologyVocabularyTerm(
                    iri=str(subject),
                    name=_first_literal(graph, subject, SKOS.prefLabel)
                    or _local_name(subject),
                    node_type=node_type,
                    description=_first_literal(
                        graph,
                        subject,
                        URIRef(f"{NW}description"),
                    ),
                    aliases=sorted(_literal_values(graph, subject, SKOS.altLabel)),
                    relationships=relationships,
                )
            )
    rules: list[OntologyRule] = []
    for class_iri, rule_type in rule_types.items():
        for subject in graph.subjects(RDF.type, URIRef(class_iri)):
            if isinstance(subject, URIRef):
                rules.append(
                    OntologyRule(
                        iri=str(subject),
                        name=_first_literal(graph, subject, SKOS.prefLabel)
                        or _local_name(subject),
                        rule_type=rule_type,
                        description=_first_literal(
                            graph,
                            subject,
                            URIRef(f"{NW}description"),
                        ),
                    )
                )
    shapes: list[OntologyShape] = []
    for shape in shapes_graph.subjects(RDF.type, SH.NodeShape):
        if not isinstance(shape, URIRef):
            continue
        target_classes = [
            _local_name(target)
            for target in shapes_graph.objects(shape, SH.targetClass)
            if isinstance(target, URIRef)
        ]
        constraints: list[str] = []
        for property_shape in shapes_graph.objects(shape, SH.property):
            path = next(shapes_graph.objects(property_shape, SH.path), None)
            if path is None:
                continue
            parts = [_local_name(path)]
            for predicate, label in [
                (SH.minCount, "min"),
                (SH.maxCount, "max"),
                (SH.datatype, "datatype"),
                (SH["class"], "class"),
                (SH.pattern, "pattern"),
            ]:
                value = next(shapes_graph.objects(property_shape, predicate), None)
                if value is not None:
                    parts.append(f"{label}: {_local_name(value)}")
            constraints.append(", ".join(parts))
        shapes.append(
            OntologyShape(
                name=_local_name(shape),
                target_classes=sorted(target_classes),
                constraints=constraints,
            )
        )
    return OntologySummary(
        vocabulary=sorted(vocabulary, key=lambda item: (item.node_type, item.name)),
        classes=classes,
        properties=properties,
        relationships={
            relationship_names[str(predicate)]: sorted(
                {
                    f"{_local_name(source)} -> {_local_name(target)}"
                    for source, _, target in graph.triples((None, predicate, None))
                    if isinstance(source, URIRef) and isinstance(target, URIRef)
                }
            )
            for predicate in relationship_predicates
        },
        reasoning_rules=sorted(rules, key=lambda item: (item.rule_type, item.name)),
        shapes=sorted(shapes, key=lambda item: item.name),
    )
