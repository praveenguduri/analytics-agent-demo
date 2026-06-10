"""Database catalog and result models."""

from pydantic import BaseModel, Field


class CatalogColumn(BaseModel):
    schema_name: str
    table_name: str
    column_name: str
    data_type: str
    nullable: bool
    ordinal_position: int

    @property
    def qualified_name(self) -> str:
        return f"{self.schema_name}.{self.table_name}.{self.column_name}"


class CatalogForeignKey(BaseModel):
    name: str
    source_schema: str
    source_table: str
    source_columns: list[str]
    target_schema: str
    target_table: str
    target_columns: list[str]


class CatalogIndex(BaseModel):
    schema_name: str
    table_name: str
    index_name: str
    columns: list[str] = Field(default_factory=list)
    unique: bool
    primary: bool


class CatalogPartition(BaseModel):
    schema_name: str
    table_name: str
    strategy: str
    key_definition: str


class CatalogTableProfile(BaseModel):
    schema_name: str
    table_name: str
    estimated_rows: int = Field(ge=0)
    total_bytes: int = Field(ge=0)
    index_bytes: int = Field(ge=0)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema_name}.{self.table_name}"


class DatabaseCatalog(BaseModel):
    database_name: str
    columns: list[CatalogColumn] = Field(default_factory=list)
    foreign_keys: list[CatalogForeignKey] = Field(default_factory=list)
    indexes: list[CatalogIndex] = Field(default_factory=list)
    partitions: list[CatalogPartition] = Field(default_factory=list)
    table_profiles: list[CatalogTableProfile] = Field(default_factory=list)

    def column_names(self) -> set[str]:
        return {column.qualified_name for column in self.columns}

    def table_names(self) -> set[str]:
        return {
            f"{column.schema_name}.{column.table_name}"
            for column in self.columns
        }


class QueryColumn(BaseModel):
    name: str
    data_type: str | None = None


class QueryResult(BaseModel):
    columns: list[QueryColumn]
    rows: list[dict[str, object]]
    row_count: int
    elapsed_ms: float
