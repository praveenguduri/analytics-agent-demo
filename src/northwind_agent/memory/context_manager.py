"""Session-context merge, reference, and expiry behavior."""

from datetime import date
import json
import re

from northwind_agent.agent.model_client import ModelClient, StructuredCompletionError
from northwind_agent.agent.models import AgentContext
from northwind_agent.core.paths import asset_path
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.memory.models import (
    FollowUpExtraction,
    FollowUpExtractionProposal,
    FollowUpOperation,
    FollowUpOperationType,
    FollowUpResolution,
    PeriodDirection,
    SessionContext,
)
from northwind_agent.semantic.query import (
    SemanticFilter,
    SemanticSort,
    SortDirection,
    TimeRange,
)

CUSTOMER_COUNTRY_IRI = "https://example.com/northwind/CustomerCountry"
COUNTRY_FILTER_PATTERN = re.compile(
    r"\b(?:in|from)\s+([A-Z][A-Za-z .'-]{1,40}?)(?:[?.!,]|$)"
)
YEAR_PATTERN = re.compile(r"\b((?:19|20)\d{2})\b")
YEAR_RANGE_PATTERN = re.compile(
    r"\b(?:from\s+)?((?:19|20)\d{2})\s+(?:to|through|-)\s+"
    r"((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
NEXT_YEARS_PATTERN = re.compile(
    r"\b(?:for\s+)?(?:the\s+)?next\s+(\d{1,2})\s+years?\b",
    re.IGNORECASE,
)
PREVIOUS_YEARS_PATTERN = re.compile(
    r"\b(?:for\s+)?(?:the\s+)?(?:previous|prior|last)\s+"
    r"(\d{1,2})\s+years?\b",
    re.IGNORECASE,
)
DIMENSION_MEMBER_PATTERN = re.compile(
    r"^\s*(?P<member>[A-Za-z0-9][A-Za-z0-9 &/'.,()-]{0,80}?)\s+"
    r"(?:net\s+)?(?:revenue|sales|units sold|order count|"
    r"freight cost|discount amount)\b",
    re.IGNORECASE,
)
FOLLOW_UP_CUE_PATTERN = re.compile(
    r"\b(what about|how about|only|instead|now|same|from now on)\b",
    re.IGNORECASE,
)
NO_CHART_PATTERN = re.compile(
    r"\b(no chart|without (?:a )?chart|table only|text only)\b",
    re.IGNORECASE,
)
CHART_PATTERN = re.compile(
    r"\b(show|include|add|with|use|plot)\s+(?:a\s+)?"
    r"(?:(?:line|bar)\s+)?charts?\b|"
    r"\bcharts?\s+first\b",
    re.IGNORECASE,
)
CHART_TYPE_PATTERN = re.compile(
    r"\b(?P<mark>line|bar)\s+charts?\b",
    re.IGNORECASE,
)
STANDALONE_REQUEST_PATTERN = re.compile(
    r"^\s*(?:can\s+you\s+)?(?:show|list|display|give)\b",
    re.IGNORECASE,
)
REFERENCE_PATTERN = re.compile(
    r"\b(it|this|that|these|those|same|instead|now|previous|prior|"
    r"current|active|keep|change|only|what about|how about)\b",
    re.IGNORECASE,
)


class FollowUpOperationError(ValueError):
    """Raised when proposed follow-up edits are ambiguous or invalid."""


def chart_preference(message: str) -> bool | None:
    """Return an explicitly requested chart preference, if present."""

    if NO_CHART_PATTERN.search(message):
        return False
    if CHART_PATTERN.search(message):
        return True
    return None


def chart_mark_preference(message: str) -> str | None:
    """Return an explicitly requested chart mark, if present."""

    match = CHART_TYPE_PATTERN.search(message)
    return match.group("mark").casefold() if match is not None else None


def requires_active_query(message: str) -> bool:
    """Return whether a message clearly refers to prior session state."""

    return bool(
        FOLLOW_UP_CUE_PATTERN.search(message)
        or NEXT_YEARS_PATTERN.search(message)
        or PREVIOUS_YEARS_PATTERN.search(message)
        or (
            (
                chart_preference(message) is not None
                or chart_mark_preference(message) is not None
            )
            and len(message.split()) <= 5
        )
    )


def looks_like_standalone_request(message: str) -> bool:
    """Recognize explicit fresh requests inside an existing browser session."""

    return bool(
        STANDALONE_REQUEST_PATTERN.search(message)
        and not REFERENCE_PATTERN.search(message)
    )


def deterministic_follow_up_extraction(
    message: str,
    session: SessionContext | None,
) -> FollowUpExtraction | None:
    """Extract high-confidence operations without a model call."""

    if session is None or session.last_semantic_query is None:
        if requires_active_query(message):
            raise FollowUpOperationError(
                "This follow-up needs an active analysis in the current "
                "session. Run the initial analysis first, then retry it."
            )
        return None
    country_match = COUNTRY_FILTER_PATTERN.search(message)
    year_range_match = YEAR_RANGE_PATTERN.search(message)
    year_match = YEAR_PATTERN.search(message)
    next_years_match = NEXT_YEARS_PATTERN.search(message)
    previous_years_match = PREVIOUS_YEARS_PATTERN.search(message)
    member_match = DIMENSION_MEMBER_PATTERN.search(message)
    explicit_chart = chart_preference(message)
    explicit_chart_mark = chart_mark_preference(message)
    has_cue = bool(FOLLOW_UP_CUE_PATTERN.search(message))
    has_relative_period = (
        next_years_match is not None or previous_years_match is not None
    )
    short_presentation_command = (
        (
            explicit_chart is not None
            or explicit_chart_mark is not None
        )
        and len(message.split()) <= 5
    )
    if not has_cue and not has_relative_period and not short_presentation_command:
        return None
    if (
        country_match is None
        and year_range_match is None
        and year_match is None
        and next_years_match is None
        and previous_years_match is None
        and member_match is None
        and explicit_chart is None
        and explicit_chart_mark is None
    ):
        return None

    operations: list[FollowUpOperation] = []
    if country_match is not None:
        country = country_match.group(1).strip()
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_FILTER,
                dimension_iri=CUSTOMER_COUNTRY_IRI,
                value=country,
            )
        )
    if year_range_match is not None:
        start_year = int(year_range_match.group(1))
        end_year = int(year_range_match.group(2))
        if end_year < start_year:
            return None
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_PERIOD,
                start_year=start_year,
                end_year=end_year,
            )
        )
    elif year_match is not None:
        year = int(year_match.group(1))
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_PERIOD,
                start_year=year,
                end_year=year,
            )
        )
    elif next_years_match is not None:
        years = int(next_years_match.group(1))
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SHIFT_PERIOD,
                direction=PeriodDirection.NEXT,
                years=years,
            )
        )
    elif previous_years_match is not None:
        years = int(previous_years_match.group(1))
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SHIFT_PERIOD,
                direction=PeriodDirection.PREVIOUS,
                years=years,
            )
        )
    if member_match is not None and session.last_semantic_query.dimension_iris:
        dimension_iri = session.last_semantic_query.dimension_iris[0]
        member = member_match.group("member").strip()
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_FILTER,
                dimension_iri=dimension_iri,
                value=member,
            )
        )
    if explicit_chart is False:
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_CHART,
                enabled=False,
            )
        )
    elif explicit_chart is True:
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_CHART,
                enabled=True,
            )
        )
    if explicit_chart_mark is not None:
        operations.append(
            FollowUpOperation(
                operation=FollowUpOperationType.SET_CHART_TYPE,
                chart_mark=explicit_chart_mark,
            )
        )
    return FollowUpExtraction(is_follow_up=True, operations=operations)


def apply_follow_up_operations(
    extraction: FollowUpExtraction,
    session: SessionContext,
    registry: SchemaRegistry,
) -> FollowUpResolution | None:
    """Validate typed operations and apply them to an immutable query copy."""

    if not extraction.is_follow_up:
        return None
    if extraction.clarification_needed:
        raise FollowUpOperationError(
            extraction.clarification_question
            or "The follow-up reference is ambiguous."
        )
    if session.last_semantic_query is None or not extraction.operations:
        return None

    query = session.last_semantic_query.model_copy(deep=True)
    disclosures: list[str] = []
    stored_chart = session.presentation.get("chart_requested", True)
    chart_requested = bool(stored_chart)
    stored_mark = session.presentation.get("chart_mark", "bar")
    chart_mark = str(stored_mark) if stored_mark in {"bar", "line"} else "bar"
    grouping_changed = any(
        operation.operation is FollowUpOperationType.SET_GROUPING
        for operation in extraction.operations
    )
    for operation in extraction.operations:
        if operation.operation is FollowUpOperationType.SET_FILTER:
            assert operation.dimension_iri is not None
            assert operation.value is not None
            if operation.dimension_iri not in registry.dimensions:
                raise FollowUpOperationError(
                    "The follow-up filter is not a governed dimension."
                )
            query.filters = [
                filter_
                for filter_ in query.filters
                if filter_.dimension_iri != operation.dimension_iri
            ]
            query.filters.append(
                SemanticFilter(
                    dimension_iri=operation.dimension_iri,
                    value=operation.value.strip(),
                )
            )
            if operation.dimension_iri == CUSTOMER_COUNTRY_IRI:
                disclosures.append(
                    f"Applied {operation.value.strip()} as a session-scoped "
                    "customer-country filter."
                )
            else:
                disclosures.append(
                    f"Applied {operation.value.strip()} as a session-scoped filter"
                    + (
                        " on the prior grouping."
                        if operation.dimension_iri in query.dimension_iris
                        else "."
                    )
                )
        elif operation.operation is FollowUpOperationType.REMOVE_FILTER:
            assert operation.dimension_iri is not None
            if operation.dimension_iri not in registry.dimensions:
                raise FollowUpOperationError(
                    "The follow-up filter is not a governed dimension."
                )
            query.filters = [
                filter_
                for filter_ in query.filters
                if filter_.dimension_iri != operation.dimension_iri
            ]
            disclosures.append("Removed a session-scoped filter.")
        elif operation.operation is FollowUpOperationType.SET_PERIOD:
            assert operation.start_year is not None
            assert operation.end_year is not None
            if operation.end_year < operation.start_year:
                raise FollowUpOperationError(
                    "The requested period ends before it starts."
                )
            query.time_range = TimeRange(
                start=date(operation.start_year, 1, 1),
                end=date(operation.end_year + 1, 1, 1),
            )
            period_label = (
                str(operation.start_year)
                if operation.start_year == operation.end_year
                else f"{operation.start_year} through {operation.end_year}"
            )
            disclosures.append(
                f"Applied {period_label} as the session-scoped analysis period."
            )
        elif operation.operation is FollowUpOperationType.SHIFT_PERIOD:
            assert operation.direction is not None
            assert operation.years is not None
            if query.time_range is None:
                raise FollowUpOperationError(
                    "A relative period requires an active analysis period."
                )
            if operation.direction is PeriodDirection.NEXT:
                start_year = query.time_range.end.year
                end_year = start_year + operation.years
                label = "next"
            else:
                end_year = query.time_range.start.year
                start_year = end_year - operation.years
                label = "previous"
            query.time_range = TimeRange(
                start=date(start_year, 1, 1),
                end=date(end_year, 1, 1),
            )
            disclosures.append(
                f"Applied the {label} {operation.years} years "
                + (
                    "after the prior analysis period."
                    if operation.direction is PeriodDirection.NEXT
                    else "before the prior analysis period."
                )
            )
        elif operation.operation is FollowUpOperationType.SET_CHART:
            assert operation.enabled is not None
            chart_requested = operation.enabled
            disclosures.append(
                "Applied the session-scoped chart presentation."
                if operation.enabled
                else "Applied the session-scoped table-only presentation."
            )
        elif operation.operation is FollowUpOperationType.SET_CHART_TYPE:
            assert operation.chart_mark is not None
            chart_mark = operation.chart_mark
            chart_requested = True
            disclosures.append(
                f"Applied a session-scoped {chart_mark} chart presentation."
            )
        elif operation.operation is FollowUpOperationType.SET_LIMIT:
            assert operation.limit is not None
            query.limit = operation.limit
            disclosures.append(
                f"Applied a session-scoped result limit of {operation.limit}."
            )
        elif operation.operation is FollowUpOperationType.SET_METRIC:
            assert operation.metric_iri is not None
            if operation.metric_iri not in registry.metrics:
                raise FollowUpOperationError(
                    "The requested metric is not governed."
                )
            query.metric_iri = operation.metric_iri
            metric_alias = registry.metrics[
                operation.metric_iri
            ].expression_id.removesuffix("_expression")
            direction = (
                query.sort[0].direction
                if query.sort
                else SortDirection.DESC
            )
            query.sort = [
                SemanticSort(field=metric_alias, direction=direction)
            ]
            disclosures.append("Changed the session-scoped metric.")
        elif operation.operation is FollowUpOperationType.SET_GROUPING:
            assert operation.dimension_iris is not None
            unknown = set(operation.dimension_iris) - set(registry.dimensions)
            if unknown:
                raise FollowUpOperationError(
                    "The requested grouping contains an ungoverned dimension."
                )
            query.dimension_iris = list(dict.fromkeys(operation.dimension_iris))
            disclosures.append("Changed the session-scoped grouping.")

    metric = registry.metrics[query.metric_iri]
    if metric.default_time_field == "none" and query.time_range is not None:
        query.time_range = None
        disclosures.append(
            "Removed the inherited time period because this metric is timeless."
        )
    if metric.supports_dimensionless and not grouping_changed:
        query.dimension_iris = []
    if not query.dimension_iris:
        chart_requested = False

    return FollowUpResolution(
        semantic_query=query,
        chart_requested=chart_requested,
        chart_mark=chart_mark,
        presentation={
            "chart_requested": chart_requested,
            "chart_mark": chart_mark,
        },
        disclosures=disclosures,
    )


async def resolve_follow_up_hybrid(
    message: str,
    session: SessionContext | None,
    model: ModelClient,
    registry: SchemaRegistry,
) -> FollowUpResolution | None:
    """Use deterministic extraction first, then structured model operations."""

    if session is None or session.last_semantic_query is None:
        if requires_active_query(message):
            raise FollowUpOperationError(
                "This follow-up needs an active analysis in the current "
                "session. Run the initial analysis first, then retry it."
            )
        return None
    extraction = deterministic_follow_up_extraction(message, session)
    if extraction is None:
        if looks_like_standalone_request(message):
            return None
        prompt = asset_path(
            "config",
            "prompts",
            "follow_up_operations.md",
        ).read_text(encoding="utf-8")
        payload = {
            "message": message,
            "active_query": session.last_semantic_query.model_dump(mode="json"),
            "allowed_metrics": [
                {
                    "iri": metric.iri,
                    "output_name": metric.expression_id.removesuffix(
                        "_expression"
                    ),
                    "grain": metric.grain,
                }
                for metric in sorted(
                    registry.metrics.values(),
                    key=lambda item: item.iri,
                )
            ],
            "allowed_dimensions": [
                {
                    "iri": dimension.iri,
                    "field": dimension.field,
                    "grain": dimension.grain,
                }
                for dimension in sorted(
                    registry.dimensions.values(),
                    key=lambda item: item.iri,
                )
            ],
        }
        try:
            proposal = await model.complete_structured(
                system_prompt=prompt,
                user_prompt=json.dumps(payload),
                response_model=FollowUpExtractionProposal,
            )
        except StructuredCompletionError:
            return None
        extraction = proposal.to_extraction()
    return apply_follow_up_operations(extraction, session, registry)


def resolve_follow_up(
    message: str,
    session: SessionContext | None,
    registry: SchemaRegistry,
) -> FollowUpResolution | None:
    """Resolve deterministic follow-ups for tests and fast-path callers."""

    extraction = deterministic_follow_up_extraction(message, session)
    if extraction is None or session is None:
        return None
    return apply_follow_up_operations(extraction, session, registry)


def follow_up_query(
    context: AgentContext,
    registry: SchemaRegistry,
) -> FollowUpResolution | None:
    """Resolve a follow-up from an assembled agent context."""

    return context.follow_up or resolve_follow_up(
        context.request_message,
        context.session,
        registry,
    )


def effective_chart_requested(context: AgentContext) -> bool:
    """Apply explicit and session presentation preferences to a plan."""

    explicit = chart_preference(context.request_message)
    if explicit is not None:
        return explicit
    if context.session is not None:
        stored = context.session.presentation.get("chart_requested")
        if isinstance(stored, bool):
            return stored
    return context.intent.chart_requested


def effective_chart_mark(context: AgentContext) -> str:
    """Apply explicit and session chart-type preferences to a plan."""

    if context.follow_up is not None:
        return context.follow_up.chart_mark
    explicit = chart_mark_preference(context.request_message)
    if explicit is not None:
        return explicit
    if context.session is not None:
        stored = context.session.presentation.get("chart_mark")
        if stored in {"bar", "line"}:
            return str(stored)
    return "bar"
