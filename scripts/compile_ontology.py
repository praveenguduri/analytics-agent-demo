"""Validate, compile, project, and verify an ontology release."""

import asyncio
from pathlib import Path

from northwind_agent.core.config import load_settings
from northwind_agent.graph.client import create_graph_client
from northwind_agent.graph.integrity import verify_graph_integrity
from northwind_agent.graph.projector import project_graph
from northwind_agent.ontology.compiler import compile_ontology, load_mapping_bundle
from northwind_agent.ontology.parser import parse_ontology
from northwind_agent.ontology.release import publish_release
from northwind_agent.ontology.validator import validate_ontology

ROOT = Path(__file__).resolve().parents[1]


async def compile_and_publish() -> None:
    data = parse_ontology(
        [
            ROOT / "ontology/vocabulary/northwind.ttl",
            ROOT / "ontology/examples/canonical_questions.ttl",
        ]
    )
    shapes = parse_ontology(ROOT / "ontology/shapes/northwind.shacl.ttl")
    validate_ontology(data, shapes)
    compiled = compile_ontology(data, load_mapping_bundle(ROOT / "mappings"))
    release = publish_release(compiled)

    settings = load_settings()
    client = create_graph_client(
        uri=settings.neo4j_uri,
        username=settings.neo4j_username,
        password=settings.neo4j_password.get_secret_value(),
        timeout_seconds=settings.service_timeout_seconds,
    )
    try:
        await project_graph(client, compiled)
        integrity = await verify_graph_integrity(client, release.release_id)
    finally:
        await client.close()

    print(
        release.model_dump_json(),
        integrity.model_dump_json(),
        sep="\n",
    )


def main() -> None:
    asyncio.run(compile_and_publish())


if __name__ == "__main__":
    main()
