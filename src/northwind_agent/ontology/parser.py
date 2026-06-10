"""RDF/Turtle parsing."""

from collections.abc import Iterable
from pathlib import Path

from rdflib import Graph


def parse_ontology(source: str | Path | Iterable[str | Path]) -> Graph:
    """Parse one or more Turtle files into a single RDF graph."""

    sources = [source] if isinstance(source, (str, Path)) else list(source)
    graph = Graph()
    for item in sources:
        graph.parse(Path(item), format="turtle")
    return graph
