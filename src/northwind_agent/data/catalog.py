"""Approved PostgreSQL catalog inspection."""

import asyncpg

from northwind_agent.data.models import (
    CatalogColumn,
    CatalogForeignKey,
    CatalogIndex,
    CatalogPartition,
    CatalogTableProfile,
    DatabaseCatalog,
)


async def inspect_catalog(
    connection: asyncpg.Connection,
    schemas: tuple[str, ...] = ("public",),
) -> DatabaseCatalog:
    """Read governed schema and physical metadata from approved schemas."""

    database_name = str(await connection.fetchval("SELECT current_database()"))
    column_rows = await connection.fetch(
        """
        SELECT table_schema,
               table_name,
               column_name,
               data_type,
               is_nullable,
               ordinal_position
        FROM information_schema.columns
        WHERE table_schema = ANY($1::text[])
        ORDER BY table_schema, table_name, ordinal_position
        """,
        list(schemas),
    )
    foreign_key_rows = await connection.fetch(
        """
        SELECT constraint_name,
               source_schema,
               source_table,
               array_agg(source_column ORDER BY source_position) AS source_columns,
               target_schema,
               target_table,
               array_agg(target_column ORDER BY source_position) AS target_columns
        FROM (
            SELECT con.conname AS constraint_name,
                   source_ns.nspname AS source_schema,
                   source.relname AS source_table,
                   source_att.attname AS source_column,
                   target_ns.nspname AS target_schema,
                   target.relname AS target_table,
                   target_att.attname AS target_column,
                   source_key.ordinality AS source_position
            FROM pg_constraint con
            JOIN pg_class source ON source.oid = con.conrelid
            JOIN pg_namespace source_ns ON source_ns.oid = source.relnamespace
            JOIN pg_class target ON target.oid = con.confrelid
            JOIN pg_namespace target_ns ON target_ns.oid = target.relnamespace
            JOIN unnest(con.conkey) WITH ORDINALITY AS source_key(attnum, ordinality)
                ON true
            JOIN unnest(con.confkey) WITH ORDINALITY AS target_key(attnum, ordinality)
                ON target_key.ordinality = source_key.ordinality
            JOIN pg_attribute source_att
                ON source_att.attrelid = source.oid
               AND source_att.attnum = source_key.attnum
            JOIN pg_attribute target_att
                ON target_att.attrelid = target.oid
               AND target_att.attnum = target_key.attnum
            WHERE con.contype = 'f'
              AND source_ns.nspname = ANY($1::text[])
        ) keys
        GROUP BY constraint_name,
                 source_schema,
                 source_table,
                 target_schema,
                 target_table
        ORDER BY source_schema, source_table, constraint_name
        """,
        list(schemas),
    )
    index_rows = await connection.fetch(
        """
        SELECT namespace.nspname AS schema_name,
               table_class.relname AS table_name,
               index_class.relname AS index_name,
               array_remove(array_agg(attribute.attname ORDER BY keys.ordinality), NULL)
                   AS columns,
               index.indisunique AS is_unique,
               index.indisprimary AS is_primary
        FROM pg_index index
        JOIN pg_class table_class ON table_class.oid = index.indrelid
        JOIN pg_namespace namespace ON namespace.oid = table_class.relnamespace
        JOIN pg_class index_class ON index_class.oid = index.indexrelid
        LEFT JOIN unnest(index.indkey) WITH ORDINALITY AS keys(attnum, ordinality)
            ON true
        LEFT JOIN pg_attribute attribute
            ON attribute.attrelid = table_class.oid
           AND attribute.attnum = keys.attnum
        WHERE namespace.nspname = ANY($1::text[])
        GROUP BY namespace.nspname,
                 table_class.relname,
                 index_class.relname,
                 index.indisunique,
                 index.indisprimary
        ORDER BY namespace.nspname, table_class.relname, index_class.relname
        """,
        list(schemas),
    )
    partition_rows = await connection.fetch(
        """
        SELECT namespace.nspname AS schema_name,
               table_class.relname AS table_name,
               CASE partition.partstrat
                   WHEN 'r' THEN 'range'
                   WHEN 'l' THEN 'list'
                   WHEN 'h' THEN 'hash'
               END AS strategy,
               pg_get_partkeydef(table_class.oid) AS key_definition
        FROM pg_partitioned_table partition
        JOIN pg_class table_class ON table_class.oid = partition.partrelid
        JOIN pg_namespace namespace ON namespace.oid = table_class.relnamespace
        WHERE namespace.nspname = ANY($1::text[])
        ORDER BY namespace.nspname, table_class.relname
        """,
        list(schemas),
    )
    profile_rows = await connection.fetch(
        """
        SELECT namespace.nspname AS schema_name,
               table_class.relname AS table_name,
               GREATEST(table_class.reltuples::bigint, 0) AS estimated_rows,
               pg_total_relation_size(table_class.oid) AS total_bytes,
               pg_indexes_size(table_class.oid) AS index_bytes
        FROM pg_class table_class
        JOIN pg_namespace namespace ON namespace.oid = table_class.relnamespace
        WHERE namespace.nspname = ANY($1::text[])
          AND table_class.relkind IN ('r', 'p')
        ORDER BY namespace.nspname, table_class.relname
        """,
        list(schemas),
    )
    return DatabaseCatalog(
        database_name=database_name,
        columns=[
            CatalogColumn(
                schema_name=str(row["table_schema"]),
                table_name=str(row["table_name"]),
                column_name=str(row["column_name"]),
                data_type=str(row["data_type"]),
                nullable=str(row["is_nullable"]) == "YES",
                ordinal_position=int(row["ordinal_position"]),
            )
            for row in column_rows
        ],
        foreign_keys=[
            CatalogForeignKey(
                name=str(row["constraint_name"]),
                source_schema=str(row["source_schema"]),
                source_table=str(row["source_table"]),
                source_columns=[str(value) for value in row["source_columns"]],
                target_schema=str(row["target_schema"]),
                target_table=str(row["target_table"]),
                target_columns=[str(value) for value in row["target_columns"]],
            )
            for row in foreign_key_rows
        ],
        indexes=[
            CatalogIndex(
                schema_name=str(row["schema_name"]),
                table_name=str(row["table_name"]),
                index_name=str(row["index_name"]),
                columns=[str(value) for value in row["columns"]],
                unique=bool(row["is_unique"]),
                primary=bool(row["is_primary"]),
            )
            for row in index_rows
        ],
        partitions=[
            CatalogPartition(
                schema_name=str(row["schema_name"]),
                table_name=str(row["table_name"]),
                strategy=str(row["strategy"]),
                key_definition=str(row["key_definition"]),
            )
            for row in partition_rows
        ],
        table_profiles=[
            CatalogTableProfile(
                schema_name=str(row["schema_name"]),
                table_name=str(row["table_name"]),
                estimated_rows=int(row["estimated_rows"]),
                total_bytes=int(row["total_bytes"]),
                index_bytes=int(row["index_bytes"]),
            )
            for row in profile_rows
        ],
    )
