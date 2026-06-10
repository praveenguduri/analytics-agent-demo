"""Run the golden and adversarial evaluation suites."""

import argparse
import asyncio
from pathlib import Path

from northwind_agent.agent.models import AgentRequest, AgentResponse
from northwind_agent.agent.orchestrator import run_agent
from northwind_agent.api.dependencies import build_dependencies
from northwind_agent.core.config import load_settings
from northwind_agent.evaluation.golden import load_golden_questions
from northwind_agent.evaluation.report import build_report, render_report
from northwind_agent.evaluation.runner import run_evaluation


async def evaluate(output: Path | None) -> bool:
    """Run live evaluation and optionally write the structured report."""

    dataset = load_golden_questions()
    dependencies = build_dependencies(load_settings())
    try:
        registry = await dependencies.schema_registry()

        async def invoke(request: AgentRequest) -> AgentResponse:
            return await run_agent(
                request,
                model=dependencies.model,
                graph=dependencies.graph,
                postgres=dependencies.postgres,
                schema_registry=registry,
                session_store=dependencies.session_store,
                audit_repository=dependencies.audit_repository,
                langfuse=dependencies.langfuse,
            )

        results = await run_evaluation(dataset, invoke)
    finally:
        await dependencies.close()
    report = build_report(dataset, results)
    print(render_report(report))
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            report.model_dump_json(indent=2),
            encoding="utf-8",
        )
        print(f"\nStructured report: {output}")
    return report.passed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluation/report.json"),
    )
    args = parser.parse_args()
    passed = asyncio.run(evaluate(args.output))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
