"""Golden-question dataset loading."""

from pathlib import Path

import yaml

from northwind_agent.evaluation.models import EvaluationDataset

ROOT = Path(__file__).resolve().parents[3]


def load_golden_questions(
    path: str | Path | None = None,
) -> EvaluationDataset:
    """Load and validate the executable golden-question contract."""

    source = Path(path) if path is not None else ROOT / "evaluation/golden_questions.yaml"
    payload = yaml.safe_load(source.read_text(encoding="utf-8"))
    return EvaluationDataset.model_validate(payload)
