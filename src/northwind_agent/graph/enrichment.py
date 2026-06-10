"""Catalog statistics, partition, index, and hint enrichment."""

from datetime import UTC, datetime

from pydantic import BaseModel

from northwind_agent.data.models import DatabaseCatalog
from northwind_agent.graph.client import GraphClient


class CatalogEnrichmentReport(BaseModel):
    observed_at: datetime
    table_profiles: int
    indexes: int
    partitions: int


async def enrich_runtime_graph(
    client: GraphClient,
    catalog: DatabaseCatalog,
) -> CatalogEnrichmentReport:
    """Replace discovered physical metadata without changing governed nodes."""

    observed_at = datetime.now(UTC)
    table_rows = [
        {
            **profile.model_dump(),
            "qualified_name": profile.qualified_name,
            "key": f"catalog:table:{profile.qualified_name}",
            "observed_at": observed_at.isoformat(),
            "authority": "catalog",
            "provenance": "postgresql_catalog",
        }
        for profile in catalog.table_profiles
    ]
    index_rows = [
        {
            **index.model_dump(),
            "qualified_table": f"{index.schema_name}.{index.table_name}",
            "key": (
                f"catalog:index:{index.schema_name}.{index.table_name}."
                f"{index.index_name}"
            ),
            "observed_at": observed_at.isoformat(),
            "authority": "catalog",
            "provenance": "postgresql_catalog",
        }
        for index in catalog.indexes
    ]
    partition_rows = [
        {
            **partition.model_dump(),
            "qualified_table": f"{partition.schema_name}.{partition.table_name}",
            "key": f"catalog:partition:{partition.schema_name}.{partition.table_name}",
            "observed_at": observed_at.isoformat(),
            "authority": "catalog",
            "provenance": "postgresql_catalog",
        }
        for partition in catalog.partitions
    ]
    async with client.driver.session() as session:
        async with await session.begin_transaction() as transaction:
            await transaction.run(
                "MATCH (node:RuntimeNode {authority: 'catalog'}) DETACH DELETE node"
            )
            await transaction.run(
                """
                UNWIND $rows AS row
                CREATE (profile:RuntimeNode:CatalogTableProfile)
                SET profile = row
                WITH profile, row
                MATCH (release:OntologyRelease {singleton: true})
                MATCH (table:RuntimeNode:Table {
                    ontology_release: release.release_id,
                    source_key: 'table:' + row.qualified_name
                })
                MERGE (table)-[:HAS_DISCOVERED_PROFILE]->(profile)
                """,
                rows=table_rows,
            )
            await transaction.run(
                """
                UNWIND $rows AS row
                CREATE (index:RuntimeNode:CatalogIndex)
                SET index = row
                WITH index, row
                MATCH (profile:RuntimeNode:CatalogTableProfile {
                    qualified_name: row.qualified_table
                })
                MERGE (profile)-[:HAS_INDEX]->(index)
                """,
                rows=index_rows,
            )
            await transaction.run(
                """
                UNWIND $rows AS row
                CREATE (partition:RuntimeNode:CatalogPartition)
                SET partition = row
                WITH partition, row
                MATCH (profile:RuntimeNode:CatalogTableProfile {
                    qualified_name: row.qualified_table
                })
                MERGE (profile)-[:HAS_PARTITION_POLICY]->(partition)
                """,
                rows=partition_rows,
            )
            await transaction.commit()
    return CatalogEnrichmentReport(
        observed_at=observed_at,
        table_profiles=len(table_rows),
        indexes=len(index_rows),
        partitions=len(partition_rows),
    )
