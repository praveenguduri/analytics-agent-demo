"""Controlled plan-step execution."""

import asyncpg

from northwind_agent.agent.models import AgentContext, AgentExecution, AgentPlan, PlanAction
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.sql.compiler import compile_dimension_values
from northwind_agent.sql.diagnostics import (
    DECLINING_ENGAGEMENT,
    PRODUCT_RESTOCK_RISK,
    compile_declining_engagement,
    compile_product_restock_risk,
)
from northwind_agent.sql.executor import execute_sql
from northwind_agent.sql.models import SqlPolicy
from northwind_agent.sql.validator import validate_sql
from northwind_agent.tools.chart import ChartRequest, generate_chart
from northwind_agent.tools.models import ToolName
from northwind_agent.tools.registry import ToolRegistry, create_tool_registry
from northwind_agent.tools.sql_analysis import SqlAnalysisResult, sql_analysis


async def execute_plan(
    plan: AgentPlan,
    context: AgentContext,
    connection: asyncpg.Connection,
    registry: SchemaRegistry,
    tool_registry: ToolRegistry | None = None,
    database_role: str | None = None,
) -> AgentExecution:
    """Execute only the approved actions represented in the structured plan."""

    execution = AgentExecution()
    tools = tool_registry or create_tool_registry()
    for step in plan.steps:
        if step.action is PlanAction.REFUSE:
            continue
        if step.action is PlanAction.ANSWER_KNOWLEDGE:
            if plan.knowledge_iri is None:
                raise ValueError("Knowledge plan is missing its governed object")
            execution.knowledge = context.objects[plan.knowledge_iri]
        elif step.action is PlanAction.EXECUTE_QUERY:
            tools.require(ToolName.SQL_ANALYSIS)
            if plan.semantic_query is None:
                raise ValueError("Analysis plan is missing its semantic query")
            execution.analysis = await sql_analysis(
                connection,
                plan.semantic_query,
                registry,
                timeout_ms=plan.execution_timeout_ms,
                database_role=database_role,
            )
        elif step.action is PlanAction.ENUMERATE_DIMENSION:
            tools.require(ToolName.SQL_ANALYSIS)
            if plan.enumeration_dimension_iri is None:
                raise ValueError(
                    "Dimension enumeration plan is missing its dimension"
                )
            compiled = compile_dimension_values(
                plan.enumeration_dimension_iri,
                registry,
            )
            validate_sql(
                compiled.statement,
                SqlPolicy(
                    allowed_tables=registry.catalog.table_names(),
                    restricted_columns=registry.restricted_fields,
                ),
            )
            result = await execute_sql(
                connection,
                compiled,
                timeout_ms=plan.execution_timeout_ms,
                database_role=database_role,
            )
            execution.analysis = SqlAnalysisResult(
                **result.model_dump(),
                compiled_query=compiled,
            )
        elif step.action is PlanAction.EXECUTE_DIAGNOSTIC:
            tools.require(ToolName.SQL_ANALYSIS)
            if plan.diagnostic_type == DECLINING_ENGAGEMENT:
                compiled = compile_declining_engagement()
            elif plan.diagnostic_type == PRODUCT_RESTOCK_RISK:
                compiled = compile_product_restock_risk()
            else:
                raise ValueError(
                    f"Unsupported diagnostic type: {plan.diagnostic_type}"
                )
            validate_sql(
                compiled.statement,
                SqlPolicy(
                    allowed_tables=registry.catalog.table_names(),
                    restricted_columns=registry.restricted_fields,
                ),
            )
            result = await execute_sql(
                connection,
                compiled,
                timeout_ms=plan.execution_timeout_ms,
                database_role=database_role,
            )
            execution.analysis = SqlAnalysisResult(
                **result.model_dump(),
                compiled_query=compiled,
            )
        elif step.action is PlanAction.GENERATE_CHART:
            tools.require(ToolName.CHART_GENERATION)
            if execution.analysis is None:
                raise ValueError("Chart generation requires completed analysis")
            if plan.diagnostic_type == DECLINING_ENGAGEMENT:
                request = ChartRequest(
                    title=plan.objective,
                    category_field="customer",
                    value_field="order_count_change",
                    value_title="Change in order count",
                    mark=plan.chart_mark,
                )
            elif plan.diagnostic_type == PRODUCT_RESTOCK_RISK:
                request = ChartRequest(
                    title=plan.objective,
                    category_field="product",
                    value_field="stock_shortfall",
                    value_title="Stock shortfall",
                    mark=plan.chart_mark,
                )
            else:
                if plan.semantic_query is None:
                    raise ValueError("Chart plan is missing its semantic query")
                metric = registry.metrics[plan.semantic_query.metric_iri]
                dimension = registry.dimensions[
                    plan.semantic_query.dimension_iris[0]
                ]
                request = ChartRequest(
                    title=plan.objective,
                    category_field=dimension.grain,
                    value_field=metric.expression_id.removesuffix("_expression"),
                    value_title=execution.analysis.columns[-1].name.replace(
                        "_", " "
                    ).title(),
                    mark=plan.chart_mark,
                )
            execution.chart = generate_chart(execution.analysis, request)
        elif step.action is PlanAction.COMPOSE_RESPONSE:
            continue
        else:
            raise ValueError(f"Unsupported plan action: {step.action}")
    return execution
