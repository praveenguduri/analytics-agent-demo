"""SHACL and compiler-level ontology validation."""

from pyshacl import validate
from rdflib import Graph

from northwind_agent.ontology.models import ValidationReport


class OntologyValidationError(ValueError):
    """Raised when an ontology release does not conform to its SHACL shapes."""


def validate_ontology(dataset: Graph, shapes: Graph) -> ValidationReport:
    """Validate an RDF graph and return a serializable report."""

    conforms, _, report_text = validate(
        data_graph=dataset,
        shacl_graph=shapes,
        inference="none",
        abort_on_first=False,
        allow_infos=False,
        allow_warnings=False,
    )
    report = ValidationReport(conforms=bool(conforms), report_text=str(report_text))
    if not report.conforms:
        raise OntologyValidationError(report.report_text)
    return report
